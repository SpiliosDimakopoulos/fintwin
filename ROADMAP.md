# Roadmap

The research items come from what does not work yet in the [paper](docs/paper/fintwin.pdf).

## Research directions

- Operating leverage by industry. The corrected model's cash flow reacts to revenue about 0.67 times as much as firms' does; the first specification reacted 2.2 times as much. Fixed-cost priors estimated per industry, or per firm with shrinkage, may do better than one prior for all.
- Feedback loops. Two of the four have no measurable effect. Either find the setting where they do, or simplify the model.
- Intervals in a regime break. Conformal revenue intervals reach 90% coverage except in the 2020 stress quarters (78%). Methods that adapt faster are an open question.
- Combining the model with the 16-quarter margin. A small weight on the model's departures helps a little. Better combinations are welcome.
- Other markets. The pipeline reads US SEC XBRL. IFRS filings (e.g. ESEF in the EU) would test whether the results travel.

## Engineering

- Test coverage for smaller modules and the TypeScript views.
- Dashboard accessibility, export of simulation results, mobile layout.

Pick an issue labelled [`good first issue`](https://github.com/SpiliosDimakopoulos/fintwin/labels/good%20first%20issue) or [`help wanted`](https://github.com/SpiliosDimakopoulos/fintwin/labels/help%20wanted), or propose something in [Discussions](https://github.com/SpiliosDimakopoulos/fintwin/discussions).
