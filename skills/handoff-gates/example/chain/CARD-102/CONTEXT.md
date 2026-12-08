# CARD-102 - Extraction, staging and model of the example dashboard

> **Stage:** 2 of 4 - extraction/model - **Card:** CARD-102
> **Chain:** CARD-101 (analysis) -> **CARD-102 (extraction/model)** ->
> CARD-103 (validation) -> CARD-104 (visualization)
> **Received:** CARD-101/indicators.md, CARD-101/fields_and_sources.md, CARD-101/queries
> **Delivering:** the data dictionary, the implementation plan, the hypothesis log and the model declaration

The `Chain:` block above is **broken across two lines on purpose**: it is the parser's known-bad
case. A parser that stopped at the first line break would return the chain without its tail, and the
fallback that treats a short map as "chain finished" would make the close come out green exactly when
the chain is broken. Running the intake here proves all four stages were read.

## Current Status

| Phase | Status |
|------|--------|
| Extraction | in progress |
| Staging | pending |
| Model | pending |
