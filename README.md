# Shared execution receipts and national study checks

[Understand Iraq today → choose a future → change a development plan → see who benefits and what it consumes → inspect the evidence.](https://github.com/modernecotech/cylinder_seal/tree/main/national/transition)

[Allocation and matched production checks](execution_receipts/settlement.py) verify that cash is allocated once and that changes in ownership face the same dated production. Cylinder Seal specifies how income and service entitlements are shared.

For [income protection during automation](https://github.com/modernecotech/cylinder_seal/tree/main/national/transition), use `rollforward` separately for outstanding public advances and cash reserves. Each period must open with the previous closing balance. Additions less reductions explain the change. Use consecutive years or a continuous month number across year boundaries. A balance still outstanding in 2051 remains visible even when every entry reconciles.

This repository checks the evidence that travels between five projects. It validates EcoCollect replay receipts, OpenSourceDataCentre recovery receipts and the accounts behind [Iraq’s national development study](https://github.com/modernecotech/cylinder_seal/tree/main/national). The receipt formats and the national model have separate contracts.

**Earlier studies.** [Compare two portfolios under one budget](https://github.com/modernecotech/cylinder_seal/tree/main/national/synergy) or [trace a maintenance payment](https://github.com/modernecotech/cylinder_seal/tree/main/national/upkeep). A run can balance while a clinic lacks power, suppliers wait for payment or households cannot cover their target spending. Passing a check establishes consistency under the stated assumptions.

[Society experiments](https://github.com/modernecotech/cylinder_seal/tree/main/national/society) use the [paired batch checks](execution_receipts/ensemble.py). Every design must face every named future once. Explicit failures remain identifiable. The frontier retains ties on all selected outcomes. Cylinder Seal chooses the objectives and their direction.

## Where to change a result

| Question | Source of the assumption or calculation | What crosses the boundary |
|---|---|---|
| Which activities can share a budget and workforce? | [Cylinder Seal](https://github.com/modernecotech/cylinder_seal/tree/main/national) | Annual order decisions, monthly national accounts, regional effects and household outcomes |
| How much electricity, water and material can firms use? | [EcoCollect](https://github.com/modernecotech/EcoCollect/tree/main/national) | Physical calculations and the integrated Baghdad account through 2046, with a separate 2047–51 extension |
| Which railway is counted? | [OpenSourceRail](https://github.com/modernecotech/OpenSourceRail/tree/main/cities/Baghdad) | Identity, construction cost and operating quantities for the full proposed metropolitan network. EcoCollect already includes its cash flows. |
| Can an AI service operate with available power and renewal funding? | [OpenSourceDataCentre](https://github.com/modernecotech/OpenSourceDataCentre/tree/main/data/ai-ready) | Subscription electricity, costs and equipment funding. The Baghdad records host stays in the city account. |
| Can another reader reproduce the exchange? | [Shared checks](execution_receipts/transition.py) and [workspace check](execution_receipts/workspace.py) | Profile compatibility, provenance, monthly balances, operator cash, shortages and reconciliation of exported accounts |

## Check a single checkout

Use Python 3.11 or later in an active virtual environment. Run these commands from `platform-automation`. The tests use local fixtures, including temporary Git repositories for the README index.

```bash
python3 -m pip install .
python3 -B -m unittest discover -s tests -v
python3 -B -m execution_receipts tests/replay.json tests/recovery.json
```

For a release, install the version pinned by the producer and replace the two example paths with the real receipt paths. The [v1 schema](execution_receipts/execution-receipt-v1.schema.json) covers commit identifiers, digests, runtime information and check results. Validation stops at the first unsupported or invalid receipt. The service release packager separately verifies artifact contents, revision agreement, acceptance and recovery results.

## Check the five repositories together

Place trusted Git checkouts named `cylinder_seal`, `EcoCollect`, `OpenSourceDataCentre`, `OpenSourceRail` and `platform-automation` in one directory. Use Python 3.13 for the national study. From `platform-automation`, run either check after installation.

```bash
python3 -B -m execution_receipts.workspace .. --pins-only
python3 -B -m execution_receipts.workspace ..
```

The first command works with the frozen study before paired cases were introduced. It invokes [Cylinder Seal’s snapshot verifier](https://github.com/modernecotech/cylinder_seal/blob/main/national/sync_inputs.py), including the Rail exporter. The [manifest](https://github.com/modernecotech/cylinder_seal/blob/main/national/inputs/snapshots.json) identifies the required Git revisions and SHA-256 digests. Those commits must be available locally. Later documentation changes are fine if the referenced source files still match. Neither command refreshes snapshots.

The second command includes the first check. It follows inline links from the five front READMEs to the local national study, then runs a fresh **Storage + Trade and reuse** case in a temporary directory. It checks the full 2027–51 record.

- **Budget and freight.** Each portfolio receives half the proposed order weights. The two together have one $130m annual programme cap inside the same $1bn allowance. Bids and replacement parts share port space. Customs activity and freight handled can increase the following year’s capacity. Removing the freight effect must leave the first year unchanged and affect at least one later year of this restricted port trial.
- **City payments.** Each month, `rail capital` plus `Baghdad service` must equal one twelfth of the integrated city cash in USD, converted to millions. Checking total central payments also catches an extra charge under a different name.
- **Electricity.** Annual railway GWh and hosting kWh are converted separately to monthly GWh. Business AI energy must reconcile to active subscriptions times IT kWh per user times power usage effectiveness, within the facility limit. Crew electricity must match the monthly meter.
- **Cash and resources.** The [national contract](execution_receipts/transition.py) checks monthly money, energy, water, materials, workers and population flows in USD millions, GWh, million cubic metres, tonnes and people. Each operator’s closing reserve and renewal fund carry into the next year. Draws and replacements are limited to opening balances. Visits and deposit support fit inside paid contracts. The separate power-loss diagnostic in Cylinder Seal checks that an extreme outage changes production, AI use and employment.

**Worked example.** Cell 530 assumes restricted port capacity and a later water shock. In 2027 the joint case uses the 4,500 tonnes available. Approximately 57,935 tonnes of freight handled that year add about 695 tonnes to the **2028** allowance at an assumed 1.2% conversion. Customs activity adds another 60 tonnes. Unused capacity can remain. To keep the files for inspection, run the exporter from `cylinder_seal/national` with a fresh output path.

```bash
python3 -B -m synergy.case /tmp/iraq-pair --first Storage --second "Trade and reuse" --percent 50 --cell 530 --limit 130
```

Compare `annual.csv` with `without_hub_effect.csv`. Inspect `applications.csv` and `firms.csv` for demand on port capacity, then `monthly.csv` and `transactions.csv` for the power and cash consequences. The workspace check samples one pair. [Cylinder Seal’s paired study](https://github.com/modernecotech/cylinder_seal/tree/main/national/synergy) covers the larger comparison.

## Check household spending and savings

The [household experiment](https://github.com/modernecotech/cylinder_seal/tree/main/national/household) asks which groups can pay their bills when each keeps its own savings. From `cylinder_seal/national`, export a trusted case to a fresh directory. Then run the independent check from `platform-automation`.

```bash
python3 -B -m household.case /tmp/iraq-wallet
cd ../../platform-automation
python3 -B -m execution_receipts.households /tmp/iraq-wallet
```

The default case follows three income groups in each of 18 areas over 300 months. The [checker](execution_receipts/households.py) compares `wallets.csv` with `monthly.csv` and `transactions.csv`. It tracks the assumed $3.2bn opening savings, verifies purchases and unmet spending, and requires transfers to balance within each area. With the default `case.json`, it also checks that a redirected payment fits both the donor’s surplus and the recipient’s remaining need. A balanced account can still leave households short of cash.

## Check service funding as the population grows

The [public services study](https://github.com/modernecotech/cylinder_seal/tree/main/national/services) tests whether cancelling work before tender can preserve spending per resident. Export a trusted case from `cylinder_seal/national`.

```bash
python3 -B -m services.case /tmp/iraq-services
cd ../../platform-automation
python3 -B -m execution_receipts.services /tmp/iraq-services
```

The [checker](execution_receipts/services.py) runs the household checks, then compares each month’s service target, orders and payments. It separates cancelled work from overdue bills, reconciles debt and contingency draws, and checks that Baghdad payments and the programme allowance stay protected. Spending per resident alone cannot establish service quality.

## Find a subsystem README

From `platform-automation`, generate a searchable Markdown index of tracked READMEs in the five checkouts.

```bash
python3 -B -m execution_receipts.readmes .. > ../Iraq-README-Index.md
```

The [index builder](execution_receipts/readmes.py) uses `git ls-files` and reads local titles, grouped by repository, domain and city catalogue region. It works offline. Links point to GitHub `main`, so local edits appear at those links only after publication.

## Release responsibilities and licences

The programme maintainer owns compatibility for the two public receipt formats. Before updating a consumer pin, run the fixtures and its normal producer workflow. Retain the previous pin for rollback. Use a new major contract for incompatible changes. For `iraq.transition/1`, revise an assumption at its source, review the updated snapshots in Cylinder Seal and run the national tests and comparisons before publication.

The validator and schema originated in [OpenSourceDataCentre](https://github.com/modernecotech/OpenSourceDataCentre/commit/49b373e611c3963145a404590c166ac2710adf76). The Python code is licensed under Apache-2.0. The schema, public examples and documentation are licensed under CC BY 4.0. [Original licence terms](https://github.com/modernecotech/OpenSourceDataCentre/blob/49b373e611c3963145a404590c166ac2710adf76/LICENSE.md)
