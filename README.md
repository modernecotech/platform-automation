# Shared execution receipts

EcoCollect records how it reproduced a public dossier. OpenSourceDataCentre records how it restored the public API. Both use this versioned validator for commit identifiers, digests, runtime information and check results. Each project retains its own evidence fields and acceptance decisions.

Install this repository at the commit pinned by your release, then run:

```bash
python -m execution_receipts execution-receipt.json service-recovery.json
```

The command exits unsuccessfully on the first invalid or unsupported receipt. It checks structure. The service release packager separately checks actual artifact digests, matching revisions, acceptance and recovery results. [v1 schema](execution_receipts/execution-receipt-v1.schema.json)

The programme maintainer owns compatibility for the two public formats. Before updating a consumer pin, run the fixture suite and its normal producer workflow. Retain the previous pin for rollback. Add a new major contract for an incompatible change.

The validator and schema originated in [OpenSourceDataCentre](https://github.com/modernecotech/OpenSourceDataCentre/commit/49b373e611c3963145a404590c166ac2710adf76). The Python code is licensed under Apache-2.0. The schema, public examples and documentation are licensed under CC BY 4.0. [Original licence terms](https://github.com/modernecotech/OpenSourceDataCentre/blob/49b373e611c3963145a404590c166ac2710adf76/LICENSE.md)

## National transition study

[The national balance checks](execution_receipts/transition.py) supply the separate `iraq.transition/1` profile and monthly balance contract. The study imports a digest-pinned copy for offline use. It checks source metadata, profile compatibility, numeric values, budget, supply, stock and flow residuals. Inputs are in USD millions, GWh, million cubic metres, tonnes and people. A passing row can contain shortages, unpaid bills or an unviable project. Existing public receipt formats and their validator are unchanged.

The national transition checks include an operator cash reconciliation and a paired network-loss test. `check_operator` requires opening reserves for withdrawals and opening renewal funds for replacement purchases. `check_shortage` checks a deliberately severe diagnostic on an active portfolio. Cylinder Seal runs both on simulated outcomes. The numeric tolerances verify internal consistency and response direction. They cannot validate empirical magnitudes.
