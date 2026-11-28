"""Fill the CPCS683 M8 template with the project's results (numbers from final_report.py)."""
import copy
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from lxml import etree

NS = {'c': 'http://schemas.openxmlformats.org/drawingml/2006/chart',
      'a': 'http://schemas.openxmlformats.org/drawingml/2006/main'}
prs = Presentation('template.pptx')
s1, s2, s3 = prs.slides


def shape(slide, name):
    return next(s for s in slide.shapes if s.name == name)


def set_runs(sh, texts):
    """Replace the text of each run in order, keeping the template's formatting. Extra runs are emptied."""
    runs = [r for p in sh.text_frame.paragraphs for r in p.runs]
    for i, r in enumerate(runs):
        r.text = texts[i] if i < len(texts) else ''


def drop(slide, name):
    el = shape(slide, name)._element
    el.getparent().remove(el)


def set_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def set_err(chart, sds_by_series):
    for ser, sds in zip(chart._chartSpace.findall('.//c:ser', NS), sds_by_series):
        for side in ('plus', 'minus'):
            lit = ser.find(f'.//c:errBars/c:{side}/c:numLit', NS)
            if lit is None:
                continue
            for pt in lit.findall('c:pt', NS):
                lit.remove(pt)
            lit.find('c:ptCount', NS).set('val', str(len(sds)))
            for i, v in enumerate(sds):
                pt = etree.SubElement(lit, f'{{{NS["c"]}}}pt', idx=str(i))
                etree.SubElement(pt, f'{{{NS["c"]}}}v').text = str(v)


def set_title(chart, text):
    t = chart._chartSpace.find('.//c:title//a:t', NS)
    t.text = text


# ---------------------------------------------------------------- slide 1: results
set_runs(shape(s1, 'Text 0'), ['Result: ', 'tools, not a team, took the agents to 100%'])
set_runs(shape(s1, 'Question line'), ['Main research question: ',
         'Does a team of five LLM agents reschedule berths better than one agent, and what do the agents need?'])
c1 = shape(s1, 'results-chart').chart
d = CategoryChartData()
d.categories = ['Main set, no tools', 'Main set, with tools', 'Request set, with tools']
d.add_series('One agent', (0.333, 1.0, 1.0))
d.add_series('Five agents', (0.52, 1.0, 1.0))
c1.replace_data(d)
set_err(c1, [(0.031, 0, 0), (0.035, 0, 0)])
set_title(c1, 'Solved cases (mean ± SD, 3 seeds)')
tbl = shape(s1, 'Table 0').table
rows = [('One agent', 'Five agents'),
        ('33.3 ± 3.1%', '52.0 ± 3.5%'),
        ('100.0 ± 0.0%', '100.0 ± 0.0%'),
        ('12,733', '7,456')]
labels = ['', 'Solved, no tools', 'Solved, with tools', 'Tokens / case, tools']
for r, (row, label) in enumerate(zip(rows, labels)):
    cells = tbl.rows[r].cells
    if label:
        set_runs(type('S', (), {'text_frame': cells[0].text_frame})(), [label])
    set_runs(type('S', (), {'text_frame': cells[1].text_frame})(), [row[0]])
    set_runs(type('S', (), {'text_frame': cells[2].text_frame})(), [row[1]])
set_runs(shape(s1, 'Text 1'), ['Read the gap against the spread: ',
         'without tools the 18.7-point gap was not significant (McNemar p = 0.096); with tools both solved '
         'every case in all 3 seeds (pass³ = 1.00), the team at 41% fewer tokens.'])
drop(s1, 'Shape 2'); drop(s1, 'Text 3')
set_notes(s1, 'ABOUT 1 MINUTE.\n'
          'Problem: when arrivals change, a port must move vessel calls so no two share a quay module at the same time, '
          'with the least delay.\n'
          'Question: does a team of five LLM agents do this better than one agent, and what do the agents need?\n'
          'Answer: without tools, five agents solved 52% of 50 real Port of Barcelona cases and one agent 33%; '
          'the gap was not significant (p = 0.096). With four tools that the model calls itself (conflict check, '
          'schedule check, FCFS and an exact solver), both solved 100% in all three seeds, and on 18 cases with '
          'free-text requests too. The team used 41% fewer tokens than one agent. An exact solver alone also solves '
          'every main case, at no token cost.')

# ---------------------------------------------------------------- slide 2: challenges
set_runs(shape(s2, 'Text 0'), ['Challenges: ', 'the agents did the arithmetic themselves'])
c2 = shape(s2, 'Chart 0').chart
d2 = CategoryChartData()
d2.categories = ['Missed conflict', 'False alarm', 'Invalid move', 'New conflict', 'False termination']
d2.add_series('One agent, no tools', (30, 100, 67, 39, 70))
d2.add_series('Five agents, no tools', (72, 12, 1, 4, 69))
c2.replace_data(d2)
set_title(c2, 'Error labels, runs out of 150 per system (with tools: 0 in every category)')
t3 = shape(s2, 'Text 3')
set_runs(t3, ['Biggest challenge and its cause',
              'Every error was a computation done by the model: one agent broke a rule in 67 runs; '
              '66 of the team\'s 72 failures stopped at Detection, which replied "no conflict".',
              'Our response',
              'Four tools the LLM calls: every error type fell to 0 and both systems solved 100%. '
              'Without the conflict tool, misses came back (89.3%).'])
drop(s2, 'Shape 4'); drop(s2, 'Text 5')
set_notes(s2, 'ABOUT 1 MINUTE.\n'
          'The hardest problem: the LLM agents had to compare time intervals and add durations to dates in their '
          'heads. The chart counts error labels over 150 runs per system. One agent reported false conflicts in 100 '
          'runs and broke a rule in 67. The team fixed most rule breaks, but 66 of its 72 failures ended at one role: '
          'Detection said "no conflict" without working through the timeline.\n'
          'What we changed: four tools the model calls itself. With them, every one of these error types fell to zero. '
          'The ablation confirms the cause: without the conflict tool, missed conflicts came back and solved cases '
          'fell to 89.3%.')

# ---------------------------------------------------------------- slide 3: lessons
set_runs(shape(s3, 'Text 2'), ['Main finding',
         'Tools, not more agents, made the difference: one agent 33% → 100%, five agents 52% → 100% (p < 0.001).'])
set_runs(shape(s3, 'Text 4'), ['Value of agents for this task',
         'Agents add value only where input is text: on 18 request cases the solvers solved 38.9%, the agents with '
         'tools 100%; without the Vessel agent, 72.2%.'])
set_runs(shape(s3, 'Text 6'), ['Next step',
         'Real messages from port operators and larger terminals, where 100% is no longer a ceiling.'])
set_runs(shape(s3, 'Team and links'), ['Team ', '2', ' · ', 'Alaa Al Sairafi · Lama Alhazmi · Samar Qadi',
         'Code: ', 'github.com/alaasairafi7/berth-rescheduling @ 038d84e', '   Report: ', 'paper/main.pdf'])
drop(s3, 'Template note box'); drop(s3, 'Template note text')
set_notes(s3, 'ABOUT 1 MINUTE.\n'
          'Lesson 1: the difference came from tools, not from the number of agents.\n'
          'Lesson 2: for the scheduling itself an exact solver is enough. Agents earn their cost only where part of '
          'the input is free text: urgent cargo, a crane that is not ready, a prompt injection. There the solvers '
          'solved 38.9% and the agents with tools 100%. The one role the team could not lose was the Vessel agent, '
          'which reads the vessels\' requests: without it, 72.2%.\n'
          'Next step: real operator messages and larger terminals.\n'
          'Answer to the question: a team does not beat one agent here; give the arithmetic to tools and use the '
          'agents to read language. STOP BY 3:00.\n'
          'THEN THE LIVE DEMO: python demo/live_demo.py <case chosen by the examiner, or random>. '
          'If the API fails, open demo/replay.html and pick the same case.')
for layout in prs.slide_layouts:
    for sh in layout.shapes:
        if sh.has_text_frame:
            for para in sh.text_frame.paragraphs:
                for r in para.runs:
                    if '[n]' in r.text:
                        r.text = r.text.replace('[n]', '2')
prs.save('CPCS683_Final_Presentation_Team2.pptx')
print('saved')
