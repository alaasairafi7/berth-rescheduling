"""One LLM call with retries and a full log of what happened (the trajectory's raw material)."""
import json
import os
import random
import threading
import time

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI, RateLimitError


class AgentFailure(Exception):
    """The model never produced a valid structured reply. Counts against the system."""


class InfrastructureFailure(Exception):
    """The API could not be reached (quota, network). Not the system's fault: retried later."""


def parse_json(text):
    """Accept a bare JSON object, also when wrapped in ```json fences."""
    text = (text or '').strip()
    answer = json.loads(text[text.find('{'):text.rfind('}') + 1])
    if not isinstance(answer, dict):
        raise ValueError('reply is not a JSON object')
    return answer


class LLM:
    def __init__(self, model, base_url, temperature, max_attempts=3, max_tokens=8192, max_workers=4):
        api_key = os.environ.get('DEEPSEEK_API_KEY')
        if not api_key:
            raise SystemExit('Set the DEEPSEEK_API_KEY environment variable first.')
        self.client = OpenAI(api_key=api_key, base_url=base_url, timeout=300, max_retries=0)
        self.model, self.temperature = model, temperature
        self.max_attempts, self.max_tokens = max_attempts, max_tokens
        self.gate = threading.Semaphore(max_workers)

    def _request(self, messages, tools=None):
        """Send one request. Rate limits and network errors back off and are not counted as attempts."""
        extra = {'tools': tools} if tools else {'response_format': {'type': 'json_object'}}
        for wait in [2, 4, 8, 16, 32, 64, 120]:
            try:
                with self.gate:
                    return self.client.chat.completions.create(
                        model=self.model, temperature=self.temperature, max_tokens=self.max_tokens,
                        messages=messages, **extra)
            except (RateLimitError, APIConnectionError, APITimeoutError):
                time.sleep(wait + random.random())
            except APIError as exc:
                if getattr(exc, 'status_code', 500) >= 500:
                    time.sleep(wait + random.random())
                else:
                    raise InfrastructureFailure(f'{type(exc).__name__}: {exc}')
        raise InfrastructureFailure('API unavailable after repeated retries')

    def call(self, sender, system, messages, trace, round_no, check=None):
        """Ask one agent for a JSON reply. `check` validates the message schema (Module 4)."""
        record = {'agent': sender, 'round': round_no, 'tokens_in': 0, 'tokens_out': 0,
                  'latency_s': 0.0, 'parse_retries': 0, 'model_returned': None,
                  'prompt': messages[-1]['content'], 'raw': None, 'error': None, 'rejected_replies': []}
        trace.append(record)
        for attempt in range(self.max_attempts):
            record['parse_retries'] = attempt
            start = time.perf_counter()
            response = self._request([{'role': 'system', 'content': system}] + messages)
            record['latency_s'] += time.perf_counter() - start
            if response.usage:
                record['tokens_in'] += response.usage.prompt_tokens
                record['tokens_out'] += response.usage.completion_tokens
            record['model_returned'] = response.model
            record['raw'] = response.choices[0].message.content
            try:
                answer = parse_json(record['raw'])
                if check:
                    check(answer)
                record['error'] = None
                return answer
            except (ValueError, TypeError, KeyError) as exc:
                record['error'] = f'{type(exc).__name__}: {exc}'
                record['rejected_replies'].append({'raw': record['raw'], 'error': record['error']})
        raise AgentFailure(f'{sender}: {record["error"]}')

    def call_tools(self, sender, system, messages, trace, round_no, rows, tool_names, check=None, max_tool_calls=8):
        """Ask one agent that may call tools (M7). The model decides which tool to call; Python runs it on the
        case's table and returns the result. Ends with the agent's JSON reply, validated like `call`.
        Every tool call and its result are logged in the trajectory."""
        import tools as tool_module
        specs = tool_module.specs(tool_names)
        record = {'agent': sender, 'round': round_no, 'tokens_in': 0, 'tokens_out': 0,
                  'latency_s': 0.0, 'parse_retries': 0, 'model_returned': None,
                  'prompt': messages[-1]['content'], 'raw': None, 'error': None, 'rejected_replies': [],
                  'tool_calls': []}
        trace.append(record)
        history = [{'role': 'system', 'content': system}] + list(messages)
        attempts = 0
        while True:
            budget_left = len(record['tool_calls']) < max_tool_calls
            start = time.perf_counter()
            response = self._request(history, specs if budget_left and specs else None)
            record['latency_s'] += time.perf_counter() - start
            if response.usage:
                record['tokens_in'] += response.usage.prompt_tokens
                record['tokens_out'] += response.usage.completion_tokens
            record['model_returned'] = response.model
            message = response.choices[0].message
            calls = getattr(message, 'tool_calls', None) or []
            if calls:
                history.append({'role': 'assistant', 'content': message.content or '',
                                'tool_calls': [{'id': c.id, 'type': 'function',
                                                'function': {'name': c.function.name,
                                                             'arguments': c.function.arguments}} for c in calls]})
                for c in calls:
                    result = tool_module.run_tool(rows, c.function.name, c.function.arguments)
                    if c.function.name not in tool_names:
                        result = {'error': f'tool {c.function.name} is not available to you'}
                    record['tool_calls'].append({'name': c.function.name, 'arguments': c.function.arguments,
                                                 'result': result})
                    history.append({'role': 'tool', 'tool_call_id': c.id, 'content': json.dumps(result)})
                if len(record['tool_calls']) >= max_tool_calls:
                    history.append({'role': 'user', 'content': 'Tool budget used up. Give your final JSON answer now.'})
                continue
            record['raw'] = message.content
            try:
                answer = parse_json(record['raw'])
                if check:
                    check(answer)
                record['error'] = None
                return answer
            except (ValueError, TypeError, KeyError) as exc:
                record['error'] = f'{type(exc).__name__}: {exc}'
                record['rejected_replies'].append({'raw': record['raw'], 'error': record['error']})
                attempts += 1
                record['parse_retries'] = attempts
                if attempts >= self.max_attempts:
                    raise AgentFailure(f'{sender}: {record["error"]}')
                history += [{'role': 'assistant', 'content': record['raw'] or ''},
                            {'role': 'user', 'content': f'Your reply was not valid ({record["error"]}). '
                                                        'Reply with ONLY the JSON object described above.'}]
