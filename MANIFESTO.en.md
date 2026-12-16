# dc-monitor manifesto

[Italiano](MANIFESTO.md) · **English**

**Making the electricity cost of data centers readable: what we know, what we estimate and what we cannot yet say.**

dc-monitor is an open source project. It starts from Italy to build a map of data centers and estimate the emissions linked to the electricity they use, based on the intensity of the local grid (*Scope 2 location-based*). The starting question is simple: can whoever reads a number trace it back to its source, understand what it represents and redo the calculation?

## The project's commitments

1. **Tell power and consumption apart.** For every figure we state whether it concerns installed IT power, the future capacity of a project, or the energy consumed over a period. A building and the campus that contains it are not added up; an announced power is not a consumption.
2. **Call estimates by their name.** We separate what is measured and declared from what is derived with a model. Sources, dates, units and assumptions must be open to inspection. Where the assumptions change the result, we show scenarios and sensitivity ranges. A missing figure does not become zero.
3. **Say who is represented in the totals.** In aggregates by country and year we state the scope, the number of sites covered, the coverage available and the gaps. The total of the sites that declared their data is not, on its own, the national total. An annualised scenario is not the consumption recorded in that year.
4. **Use the satellite to ask questions.** An image can reveal an inconsistency in the map; an NO₂ anomaly deserves a closer look. Neither of the two measures the emissions from electricity, nor attributes the anomaly to an operator.
5. **Keep the calculation reproducible and the judgement human.** The estimation engine is deterministic. AI may propose sources or flag anomalies; a person checks before a proposal enters the data. Corrections are documented too.
6. **Make the results reusable.** The goal is to publish aggregated data that can be downloaded, are versioned and come with methodology and attribution, within the limits set by licences and confidentiality.

## The first milestone: Italy

Test the pipeline with real data and publish a first reproducible report: a map, downloadable aggregates, sources, assumptions and coverage limits. The report must make it possible to tell measurements, estimates and missing information apart at a glance. Until that acceptance test, the prototype's results remain exploratory scenarios.

The [project roadmap](https://github.com/agent-engineering-studio/dc-monitor/issues/15) tracks the work needed to get there.
