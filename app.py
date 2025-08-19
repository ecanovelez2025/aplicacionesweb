import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

try:
    # Optional, for loading environment variables from a .env file during development
    from dotenv import load_dotenv  # type: ignore
    load_dotenv()
except Exception:
    pass

try:
    import mysql.connector  # type: ignore
    from mysql.connector import errorcode  # type: ignore
except Exception as import_error:
    print("Failed to import mysql-connector-python. Did you install dependencies?\n"
          "Run: pip install -r requirements.txt", file=sys.stderr)
    raise import_error


class Database:
    """Database helper that manages MySQL connections and schema."""

    def __init__(self) -> None:
        self.host = os.getenv("MYSQL_HOST", "127.0.0.1")
        self.port = int(os.getenv("MYSQL_PORT", "3306"))
        self.user = os.getenv("MYSQL_USER", "root")
        self.password = os.getenv("MYSQL_PASSWORD", "")
        self.database = os.getenv("MYSQL_DB", "todo_app")
        self._connection = None

    def _connect(self, with_database: bool = True):
        connection = mysql.connector.connect(
            host=self.host,
            port=self.port,
            user=self.user,
            password=self.password,
            database=self.database if with_database else None,
            autocommit=True,
        )
        return connection

    def initialize(self) -> None:
        """Ensure database and tables exist."""
        try:
            # Try connecting to target DB first
            self._connection = self._connect(with_database=True)
        except mysql.connector.Error as err:
            if err.errno == errorcode.ER_BAD_DB_ERROR:
                # Database does not exist, create it
                server_connection = self._connect(with_database=False)
                cursor = server_connection.cursor()
                cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{self.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
                cursor.close()
                server_connection.close()
                self._connection = self._connect(with_database=True)
            else:
                raise

        # Ensure schema
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        assert self._connection is not None
        cursor = self._connection.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INT AUTO_INCREMENT PRIMARY KEY,
                title VARCHAR(255) NOT NULL,
                description TEXT NULL,
                due_date DATE NULL,
                is_completed TINYINT(1) NOT NULL DEFAULT 0,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_tasks_completed (is_completed),
                INDEX idx_tasks_due_date (due_date)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """
        )
        cursor.close()

    def get_connection(self):
        if self._connection is None or not self._connection.is_connected():
            self._connection = self._connect(with_database=True)
        return self._connection


class TaskRepository:
    """CRUD operations for tasks."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def add_task(self, title: str, description: str | None, due_date_str: str | None) -> int:
        connection = self.database.get_connection()
        cursor = connection.cursor()
        due_date_value = None
        if due_date_str:
            due_date_value = self._parse_date(due_date_str)
        cursor.execute(
            "INSERT INTO tasks (title, description, due_date) VALUES (%s, %s, %s)",
            (title, description if description else None, due_date_value),
        )
        task_id = cursor.lastrowid
        cursor.close()
        return int(task_id)

    def update_task(self, task_id: int, title: str, description: str | None, due_date_str: str | None) -> None:
        connection = self.database.get_connection()
        cursor = connection.cursor()
        due_date_value = None
        if due_date_str:
            due_date_value = self._parse_date(due_date_str)
        cursor.execute(
            "UPDATE tasks SET title = %s, description = %s, due_date = %s WHERE id = %s",
            (title, description if description else None, due_date_value, task_id),
        )
        cursor.close()

    def set_completed(self, task_id: int, is_completed: bool) -> None:
        connection = self.database.get_connection()
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE tasks SET is_completed = %s WHERE id = %s",
            (1 if is_completed else 0, task_id),
        )
        cursor.close()

    def delete_task(self, task_id: int) -> None:
        connection = self.database.get_connection()
        cursor = connection.cursor()
        cursor.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
        cursor.close()

    def list_tasks(self, status_filter: str = "All") -> list[tuple]:
        connection = self.database.get_connection()
        cursor = connection.cursor()
        if status_filter == "Active":
            cursor.execute("SELECT id, title, description, due_date, is_completed FROM tasks WHERE is_completed = 0 ORDER BY created_at DESC")
        elif status_filter == "Completed":
            cursor.execute("SELECT id, title, description, due_date, is_completed FROM tasks WHERE is_completed = 1 ORDER BY created_at DESC")
        else:
            cursor.execute("SELECT id, title, description, due_date, is_completed FROM tasks ORDER BY created_at DESC")
        rows = list(cursor.fetchall())
        cursor.close()
        return rows

    @staticmethod
    def _parse_date(date_str: str | None):
        if not date_str:
            return None
        # Accept YYYY-MM-DD or DD/MM/YYYY
        cleaned = date_str.strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%m/%d/%Y"):
            try:
                return datetime.strptime(cleaned, fmt).date()
            except ValueError:
                continue
        raise ValueError("Invalid date format. Use YYYY-MM-DD or DD/MM/YYYY.")


class TodoApp(tk.Tk):
    """Tkinter GUI application for a To-Do list backed by MySQL."""

    def __init__(self, repository: TaskRepository):
        super().__init__()
        self.title("To-Do List (Tkinter + MySQL)")
        self.geometry("800x520")
        self.minsize(720, 480)

        self.repository = repository
        self.selected_task_id: int | None = None

        self._build_ui()
        self._refresh_task_list()

    def _build_ui(self) -> None:
        # Top frame for inputs
        input_frame = ttk.Frame(self, padding=10)
        input_frame.pack(side=tk.TOP, fill=tk.X)

        # Title
        ttk.Label(input_frame, text="Title").grid(row=0, column=0, sticky=tk.W, padx=(0, 8))
        self.title_var = tk.StringVar()
        self.title_entry = ttk.Entry(input_frame, textvariable=self.title_var, width=40)
        self.title_entry.grid(row=0, column=1, sticky=tk.W)

        # Due Date
        ttk.Label(input_frame, text="Due Date").grid(row=0, column=2, sticky=tk.W, padx=(16, 8))
        self.due_var = tk.StringVar()
        self.due_entry = ttk.Entry(input_frame, textvariable=self.due_var, width=18)
        self.due_entry.grid(row=0, column=3, sticky=tk.W)
        ttk.Label(input_frame, text="(YYYY-MM-DD)").grid(row=0, column=4, sticky=tk.W, padx=(6, 0))

        # Description
        ttk.Label(input_frame, text="Description").grid(row=1, column=0, sticky=tk.NW, pady=(10, 0))
        self.desc_text = tk.Text(input_frame, width=60, height=4)
        self.desc_text.grid(row=1, column=1, columnspan=4, sticky=tk.W, pady=(10, 0))

        # Buttons
        button_frame = ttk.Frame(self, padding=(10, 6))
        button_frame.pack(side=tk.TOP, fill=tk.X)

        self.add_button = ttk.Button(button_frame, text="Add Task", command=self._on_add_task)
        self.add_button.pack(side=tk.LEFT)

        self.update_button = ttk.Button(button_frame, text="Update Task", command=self._on_update_task)
        self.update_button.pack(side=tk.LEFT, padx=(8, 0))

        self.toggle_button = ttk.Button(button_frame, text="Toggle Complete", command=self._on_toggle_complete)
        self.toggle_button.pack(side=tk.LEFT, padx=(8, 0))

        self.delete_button = ttk.Button(button_frame, text="Delete Task", command=self._on_delete_task)
        self.delete_button.pack(side=tk.LEFT, padx=(8, 0))

        self.clear_button = ttk.Button(button_frame, text="Clear Inputs", command=self._clear_form)
        self.clear_button.pack(side=tk.LEFT, padx=(8, 0))

        # Filter
        filter_frame = ttk.Frame(self, padding=(10, 0))
        filter_frame.pack(side=tk.TOP, fill=tk.X)
        ttk.Label(filter_frame, text="Filter:").pack(side=tk.LEFT)
        self.filter_var = tk.StringVar(value="All")
        self.filter_combo = ttk.Combobox(filter_frame, textvariable=self.filter_var, values=["All", "Active", "Completed"], state="readonly", width=12)
        self.filter_combo.pack(side=tk.LEFT, padx=(6, 0))
        self.filter_combo.bind("<<ComboboxSelected>>", lambda e: self._refresh_task_list())

        # Treeview
        tree_frame = ttk.Frame(self, padding=10)
        tree_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        columns = ("id", "title", "due_date", "completed")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", selectmode="browse")
        self.tree.heading("id", text="ID")
        self.tree.heading("title", text="Title")
        self.tree.heading("due_date", text="Due Date")
        self.tree.heading("completed", text="Completed")
        self.tree.column("id", width=50, anchor=tk.CENTER)
        self.tree.column("title", width=320)
        self.tree.column("due_date", width=120, anchor=tk.CENTER)
        self.tree.column("completed", width=100, anchor=tk.CENTER)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)

        # Status bar
        self.status_var = tk.StringVar(value="Ready")
        status = ttk.Label(self, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status.pack(side=tk.BOTTOM, fill=tk.X)

    def _show_error(self, message: str) -> None:
        messagebox.showerror("Error", message)
        self.status_var.set(message)

    def _show_info(self, message: str) -> None:
        messagebox.showinfo("Info", message)
        self.status_var.set(message)

    def _validate_inputs(self) -> tuple[bool, str | None]:
        title = self.title_var.get().strip()
        if not title:
            return False, "Title is required."
        due_input = self.due_var.get().strip()
        if due_input:
            try:
                TaskRepository._parse_date(due_input)
            except ValueError as e:
                return False, str(e)
        return True, None

    def _clear_form(self) -> None:
        self.title_var.set("")
        self.due_var.set("")
        self.desc_text.delete("1.0", tk.END)
        self.selected_task_id = None
        self.tree.selection_remove(self.tree.selection())
        self.status_var.set("Ready")

    def _on_add_task(self) -> None:
        is_valid, error_message = self._validate_inputs()
        if not is_valid:
            self._show_error(error_message or "Invalid input")
            return
        try:
            new_id = self.repository.add_task(
                title=self.title_var.get().strip(),
                description=self.desc_text.get("1.0", tk.END).strip() or None,
                due_date_str=self.due_var.get().strip() or None,
            )
            self._refresh_task_list()
            self._show_info(f"Task added with ID {new_id}.")
            self._clear_form()
        except Exception as e:
            self._show_error(f"Failed to add task: {e}")

    def _on_update_task(self) -> None:
        if self.selected_task_id is None:
            self._show_error("Select a task to update.")
            return
        is_valid, error_message = self._validate_inputs()
        if not is_valid:
            self._show_error(error_message or "Invalid input")
            return
        try:
            self.repository.update_task(
                task_id=self.selected_task_id,
                title=self.title_var.get().strip(),
                description=self.desc_text.get("1.0", tk.END).strip() or None,
                due_date_str=self.due_var.get().strip() or None,
            )
            self._refresh_task_list()
            self._show_info("Task updated.")
        except Exception as e:
            self._show_error(f"Failed to update task: {e}")

    def _on_toggle_complete(self) -> None:
        if self.selected_task_id is None:
            self._show_error("Select a task to toggle.")
            return
        try:
            # Determine current state from selection
            selected_item = self.tree.selection()
            if not selected_item:
                return
            values = self.tree.item(selected_item[0], 'values')
            current_completed = values[3] == "Yes"
            self.repository.set_completed(self.selected_task_id, not current_completed)
            self._refresh_task_list()
            self._show_info("Completion toggled.")
        except Exception as e:
            self._show_error(f"Failed to toggle completion: {e}")

    def _on_delete_task(self) -> None:
        if self.selected_task_id is None:
            self._show_error("Select a task to delete.")
            return
        if not messagebox.askyesno("Confirm", "Delete the selected task?"):
            return
        try:
            self.repository.delete_task(self.selected_task_id)
            self._refresh_task_list()
            self._clear_form()
            self._show_info("Task deleted.")
        except Exception as e:
            self._show_error(f"Failed to delete task: {e}")

    def _on_tree_select(self, _event) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        item_id = selection[0]
        values = self.tree.item(item_id, 'values')
        # values: (id, title, due_date, completed)
        try:
            self.selected_task_id = int(values[0])
        except Exception:
            self.selected_task_id = None
        self.title_var.set(values[1])
        self.due_var.set(values[2] if values[2] else "")

        # Load description from repository for selected task for accuracy
        try:
            for row in self.repository.list_tasks(self.filter_var.get()):
                if row[0] == self.selected_task_id:
                    description_text = row[2] or ""
                    self.desc_text.delete("1.0", tk.END)
                    self.desc_text.insert("1.0", description_text)
                    break
        except Exception:
            pass

    def _refresh_task_list(self) -> None:
        try:
            for child in self.tree.get_children():
                self.tree.delete(child)
            rows = self.repository.list_tasks(self.filter_var.get())
            for row in rows:
                task_id, title, description, due_date, is_completed = row
                due_str = due_date.strftime("%Y-%m-%d") if due_date else ""
                completed_str = "Yes" if bool(is_completed) else "No"
                self.tree.insert("", tk.END, values=(task_id, title, due_str, completed_str))
            self.status_var.set(f"Loaded {len(rows)} tasks.")
        except Exception as e:
            self._show_error(f"Failed to load tasks: {e}")


def main() -> None:
    try:
        database = Database()
        database.initialize()
    except Exception as e:
        print(f"Failed to initialize database: {e}", file=sys.stderr)
        messagebox.showerror("Database Error", f"Failed to initialize database: {e}")
        sys.exit(1)

    repository = TaskRepository(database)
    app = TodoApp(repository)
    app.mainloop()


if __name__ == "__main__":
    main()

