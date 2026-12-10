---
name: volunteer-shift-planner
description: Assign qualified and available volunteers to shifts under staffing quotas and consecutive shift limits. Produce a roster and per-person CSV files.
---

# Build a volunteer rota

Express the event as an ordered list of nonoverlapping slots in one local time zone. For each slot give its start, end and required headcount for each role. Each participant needs a unique label, qualified roles and available slot IDs. Optional `minShifts`, `maxShifts` and `maxConsecutive` are counts of slots. A time gap breaks a run of consecutive shifts. Put simultaneous duties in the same slot.

From the toolbox root with Python 3.12 in a virtual environment, run the example into a new directory.

```shell
python -m pip install -r skills/volunteer-shift-planner/requirements.txt
python skills/volunteer-shift-planner/scripts/plan.py --input examples/shifts/workshop.json --output shift-result
```

A feasible result includes a role-by-slot `roster.csv`, per-person `people.csv` and structured `result.json`. CSV uses UTF-8 with BOM and semicolons. The solver checks each seat, qualification, assignment, availability and quota. Exit 2 reports infeasibility; inspect the constraint and return the conflict to the organizer. Equal workloads and minimum rest in hours are separate requirements that this model does not optimize.
