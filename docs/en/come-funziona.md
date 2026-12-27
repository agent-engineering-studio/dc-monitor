# How it works

Nobody publishes how much each Italian data centre pollutes. dc-monitor works it out by joining different public data: each one brings a piece of the calculation.

{{svg:flusso}}

## The path in five steps

1. **Find the sites.** [OpenStreetMap](dati/openstreetmap.md), the free map made by volunteers, says where the data centres are and how big each building is.
2. **Estimate the power.** The power of single sites is almost never public: [it is worked out from the floor area](algoritmi/potenza.md). The estimates [are rescaled](algoritmi/calibrazione.md) so that they add up to the known [national total](dati/potenza-nazionale.md), {{s:national_it_mw_reference|0}} MW. A [power declared](dati/potenze-dichiarate.md) by the operator, if it meets the requirements, replaces the estimate.
3. **Turn it into CO₂.** Power [becomes the electricity](algoritmi/emissioni.md) used in a year, and electricity becomes CO₂ through the grid intensity: the national value from [Ember](dati/ember.md), adjusted region by region with the [ISPRA](dati/ispra.md) factors.
4. **Check from space.** [Copernicus](dati/copernicus.md) looks at whether there is a building on the ground and whether nitrogen dioxide rose after opening. The [rules](algoritmi/satellite.md) are public.
5. **Have a person read it.** The program prepares the data and shows what changed. They go on the site only after a person has read and approved them.

## The two columns do not mix

Estimate and check stay separate. The satellite does not measure the tonnes: it looks at the ground and the air, not at the data centre's emissions. It can do only two things:

- **zero** a site's estimate, if the mapped building is still a field. Its power is then split among the other sites;
- **flag** an estimate as incomplete, if the air suggests combustion on site.

Each site gets one of four states. Today they are: consistent {{s:verification.by_status.coerente}}, underestimated {{s:verification.by_status.sottostimato}}, refuted {{s:verification.by_status.smentito}}, not checkable {{s:verification.by_status.non verificabile}}. "Consistent" means that the satellite found no contradiction, not that the value is right. Often it also means that only the building could be checked: the air comparison is possible for a few large sites, with a known opening date. On the map they read "building seen", "NO₂ rising", "building not seen" and "not checkable".

## How far to trust a figure

The assumptions in the calculation are not measurements, so every result has three values: low, central and high. The Italian total is sounder than the single sites, because it starts from a known national power. The value of a single site can be far from the truth: that is why it carries a reliability label.

- **High:** power declared by the operator and eligible.
- **Medium:** worked out from a mapped building.
- **Low:** worked out from the campus land alone.
- **Very low:** the site is a point on the map, with no size.

Part of the national power cannot be assigned to any site: today {{s:unattributed_it_mw|1}} MW. It stays in the total and is declared.

## What is not included

Only the emissions from electricity taken from the grid are counted. On-site generators, the operators' own renewable energy contracts, water, the construction of the buildings and the making of the computers are left out.

## Where the calculation runs

The site you are reading computes nothing: it shows files that are already made. The calculation runs on a computer with the full version, which you install with the [guide](guida.md).

1. A program, the *worker*, reads OpenStreetMap and Copernicus every month and Ember every year, and writes the results to a database. The other data are files that a person updates by hand.
2. A command compares the new results with the published ones. If they change a lot, it stops and asks a person to read the differences.
3. The approved files enter the project through a public change request, which anyone can see on GitHub.
4. The site is rebuilt from those files. It does not contact the sources and holds no keys.

The emissions calculation does not use artificial intelligence. An assistant such as Claude can help read documents and propose values, but a proposal enters the estimate only if a person checks the source and approves it.

## Read on

- [One site, step by step](algoritmi/esempio.md): the calculation redone with a calculator.
- [Critical issues](algoritmi/criticita.md) and [the analysis](algoritmi/analisi.md): where to look more closely.
- [All the sources](dati/index.md), one page each.
- [The keys](dati/chiavi.md): which ones you need and how to get them.
- [The map](https://agentengineering.it/dc-monitor/?lang=en) with the results.
