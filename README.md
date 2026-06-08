# AI Team Task Manager Agent

Telegram-based AI agent for creating and tracking team tasks from natural language messages.

## Main features

- Parse tasks from normal messages
- Extract title, description, assignee, deadline, priority
- Track task statuses
- List open tasks
- AI summary of active work
- Reports by status and assignee
- CSV export
- Optional private access via `ALLOWED_CHAT_IDS`

## Commands

```text
/start
/task text
/tasks
/open
/taskview ID
/status ID status
/summary
/report
/export
/clear
/myid
```

## Example

```text
Andrii should prepare the client report by Friday, high priority
```

## Tech stack

- Python
- python-telegram-bot
- Groq API
- PostgreSQL
