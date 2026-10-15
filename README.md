# Interrupt-Aware Instruction Execution Simulator

Computer Organization and Architecture course project. School of Computer Science, UPES Dehradun.
B.Tech CSE (DevOps), Batches B1 and B2.

This is a cycle-level simulator that executes a program and accepts prioritized interrupts through an
8259A-style controller. It saves and restores CPU state, dispatches each interrupt through an interrupt
vector table, and measures the service overhead of every interrupt in clock cycles.

## Repository contents

| Path | What it is |
|---|---|
| `Source Code/` | Simulator (Python), assembly programs, scenarios, tests, charts, design records |
| `590023566_COA_Project_Report.docx` / `.pdf` | Project report |
| `590023566_COA_Project_Presentation.pptx` | Presentation |

## Quick start

```
cd "Source Code"
pip install -r requirements.txt          # matplotlib, only needed for charts
python main.py test                      # 18 test cases
python main.py run scenarios/04_nested.json
python main.py run scenarios/02_single_interrupt.json --step
python -m unittest discover -s tests     # 34 unit tests
```

See `Source Code/README.md` for the full command list and design overview.

## Team

| Name | SAP ID | Batch |
|---|---|---|
| Atharva Ingale | 590023566 | B1 |
| Rachit Sharma | 590027931 | B2 |
| Darsh Mahobia | 590025635 | B2 |
| Somika Dobriyal | 590027461 | B2 |
| Piyush Mishra | 590024892 | B2 |
| Dhruv Singh Solanki | 590028285 | B2 |
