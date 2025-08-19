### Tkinter + MySQL To-Do App

Simple desktop To-Do list application built with Tkinter and MySQL.

### Features
- Add, update, delete tasks
- Toggle completion
- Optional description and due date (YYYY-MM-DD)
- Filter by All / Active / Completed

### Requirements
- Python 3.11+
- MySQL Server (local or remote)

### Setup
1. Create a `.env` from the example and set your MySQL credentials:
```bash
cp .env.example .env
```

2. Install dependencies (ideally in a virtual environment):
```bash
pip install -r requirements.txt
```

3. Ensure your MySQL server is running. The app auto-creates the database and `tasks` table if missing.

### Run
```bash
python app.py
```

### Notes
- Date formats accepted: `YYYY-MM-DD`, `DD/MM/YYYY`, `DD-MM-YYYY`, `MM/DD/YYYY`.
- All writes autocommit. Indexes on `is_completed` and `due_date`.
