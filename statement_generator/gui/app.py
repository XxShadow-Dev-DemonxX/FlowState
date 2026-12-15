"""Desktop window."""

import glob
import tkinter as tk
from tkinter import messagebox

from statement_generator import __version__
from statement_generator.convert import convert_files
from statement_generator.errors import StatementError


def generate_reports():
    files = sorted(glob.glob("data/*.csv"))
    if not files:
        messagebox.showerror("Error", "No CSV files found in data/ folder")
        return

    try:
        convert_files(files, ".")
        messagebox.showinfo("Success", "Financial statements generated successfully!")
    except StatementError as e:
        messagebox.showerror("Error", str(e))
    except Exception as e:
        messagebox.showerror("Error", f"An error occurred:\n{e}")


def main():
    root = tk.Tk()
    root.title(f"Financial Statement Generator {__version__}")
    tk.Label(root, text="Click button to generate financial statements from CSVs").pack(pady=10)
    tk.Button(root, text="Generate", command=generate_reports).pack(pady=5)
    root.mainloop()
