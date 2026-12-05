# Daily to-do digest: the recipes

Every weekday at 08:00 it reads my to-do sheet, sorts tasks into overdue, due today and missing a date, and emails me the digest. No AI at all: every step has one right answer. My most-used recipe, 80+ runs.

1 recipes, 23 steps: 0 AI, 0 formula/Python, 14 action, 9 control.

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- One recipe.

## Daily To-Do Digest Email

Scheduled weekday recipe that reads a Google Sheets task list, classifies rows into Overdue / Due Today / Missing Due Date buckets, and sends a formatted digest email via Gmail every weekday at 08:00 Europe/London.

**Starts as:** Schedule `cron 0 8 * * 1-5 Europe/London`
**Input:** none  
**Output:** none  
**Connections:** Data tables, Gmail (My Gmail account), Google Sheets (My Google Sheets account), Scheduler, Variables

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Google Sheets: get_spreadsheet_rows_v4 | Read all rows from the to-do sheet |
| 2 | ACTION | Variables: declare_list | Bucket: OVERDUE tasks |
| 3 | ACTION | Variables: declare_list | Bucket: DUE TODAY tasks |
| 4 | ACTION | Variables: declare_list | Bucket: MISSING DUE DATE tasks |
| 5 | ACTION | Data tables: truncate_table · Task digest sort | Clear stale rows from digest sort table before this run |
| 6 | ACTION | Variables: declare_variable | Compute today's date (Europe/London) as YYYY-MM-DD string |
| 7 | CONTROL | For each |  |
| 8 | CONTROL | &nbsp;&nbsp;If |  |
| 9 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If |  |
| 10 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If |  |
| 11 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · Task digest sort |  |
| 12 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else if |  |
| 13 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If |  |
| 14 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · Task digest sort |  |
| 15 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else if |  |
| 16 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Variables: insert_to_list |  |
| 17 | ACTION | Data table: read rows · Task digest sort | Read overdue rows sorted by sort_key ASC |
| 18 | ACTION | Data table: read rows · Task digest sort | Read due-today rows sorted by sort_key ASC |
| 19 | CONTROL | For each | Populate sorted overdue lines |
| 20 | ACTION | &nbsp;&nbsp;Variables: insert_to_list | Add sorted overdue line |
| 21 | CONTROL | For each | Populate sorted due-today lines |
| 22 | ACTION | &nbsp;&nbsp;Variables: insert_to_list | Add sorted due-today line |
| 23 | ACTION | Gmail: send_mail | Send daily to-do digest email |

## Data tables

- **Task digest sort**: Task, Project, due_date, Section, sort_key
