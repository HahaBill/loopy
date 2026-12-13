# The report against the course rubric

From the course's project deliverables document (final report) and the project rubric.

| Rubric item | Where the report answers it |
|---|---|
| Structure and format: professional layout, logical flow, citations, clear figures and tables | ACM template unchanged; Sections 1 to 8; every figure has a caption, units and intervals; 34 verified references |
| Depth of research: literature review, critical analysis, fundamental concepts, multiple perspectives | Section 2 (four threads, each with what it leaves open) and Table 1; Section 3 explains the agent loop, the three ways to use a teacher and the assistant; cost, reliability, privacy and student strength in Sections 3.4, 5.5 and 6 |
| Alignment with the Oct 26 proposal and the TA's feedback | Section 4.7 |
| Methodology: setup, data, models and versions, prompts, how settings were iterated | Section 4 (tasks, models with identifiers and prices, conditions, units, cost model, statistics, preregistration); Appendix A has the prompts; pilots on the dev split; Table 5 has exact identifiers |
| Results and analysis: findings tied to the questions, visualizations, analysis, implications | Section 5 and Table 3 (one row per preregistered question, with its label); Figures 4 to 7; error analysis (Table 4); Section 6 |
| Writing: tone, concision, terminology, consistent formatting | One voice; terms defined at first use (unit, strength, harm, checked note, function, generic note) |

## Each time the data or the text changes

- [ ] `python report/build/compute.py` prints `ok` (every recount matches the result files)
- [ ] `python report/build/figures.py`, then look at every figure
- [ ] `python report/build/check.py` passes
- [ ] `latexmk -pdf main.tex`: no overfull boxes, no undefined references or citations
- [ ] Look at every page of the PDF

## Before submitting

- [x] All four teachers in (stages 3, 3b, 3c), recounted from the merged rows
- [x] The demonstration application described (Section 3.4, Figure 3)
- [x] AI-use statement and contributions
- [x] `\draftfalse`, and `check.py` shows no `\todo` left
- [ ] Each author has read the final PDF
- [ ] PDF uploaded to CourseWorks ("Final Project Report", due Tue Dec 15, 11:59 PM)
