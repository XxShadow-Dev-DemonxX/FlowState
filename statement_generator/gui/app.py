import glob
import tkinter as tk
from tkinter import messagebox

from statement_generator import __version__
from statement_generator.convert import convert_files
from statement_generator.errors import OutputExistsError, StatementError


def generate_reports():
    files = sorted(glob.glob("data/*.csv"))
    if not files:
        messagebox.showerror("Error", "No CSV files found in data/ folder")
        return

    try:
        try:
            result = convert_files(files, ".")
        except OutputExistsError as e:
            if not messagebox.askyesno("Replace file?", f"{e}\nDo you want to replace it?"):
                return
            result = convert_files(files, ".", overwrite=True)
    except StatementError as e:
        messagebox.showerror("Error", str(e))
        return
    except Exception as e:
        messagebox.showerror("Error", f"Something went wrong ({type(e).__name__}): {e}")
        return

    message = f"Saved {result.path.name}"
    if result.notices:
        message += "\n\nThings to check:\n" + "\n".join(f"- {n}" for n in result.notices)
    messagebox.showinfo("Done", message)


def main():
    root = tk.Tk()
    root.title(f"Financial Statement Generator {__version__}")
    tk.Label(root, text="Click button to generate financial statements from CSVs").pack(pady=10)
    tk.Button(root, text="Generate", command=generate_reports).pack(pady=5)
    root.mainloop()
