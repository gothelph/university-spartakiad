"""Рабочее место организатора университетской спартакиады."""

import argparse
import sqlite3
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk


class Schedule:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS teams (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                faculty TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS matches (
                id INTEGER PRIMARY KEY,
                sport TEXT NOT NULL,
                starts TEXT NOT NULL,
                venue TEXT NOT NULL,
                home INTEGER NOT NULL REFERENCES teams(id),
                away INTEGER NOT NULL REFERENCES teams(id),
                home_score INTEGER CHECK (home_score >= 0),
                away_score INTEGER CHECK (away_score >= 0),
                CHECK (home != away),
                CHECK ((home_score IS NULL) = (away_score IS NULL))
            );
        """)

    def _change(self, query, values):
        with self.db:
            return self.db.execute(query, values).lastrowid

    def add_team(self, name, faculty):
        name, faculty = name.strip(), faculty.strip()
        if not name or not faculty:
            raise ValueError("Укажите название команды и факультет.")
        try:
            return self._change("INSERT INTO teams (name, faculty) VALUES (?, ?)", (name, faculty))
        except sqlite3.IntegrityError as error:
            raise ValueError("Команда с таким названием уже зарегистрирована.") from error

    def teams(self):
        return sorted(self.db.execute("SELECT id, name, faculty FROM teams"), key=lambda row: row[1].casefold())

    def add_match(self, sport, starts, venue, home, away):
        if not sport.strip() or not venue.strip():
            raise ValueError("Укажите дисциплину и площадку.")
        try:
            starts = datetime.strptime(starts.strip(), "%Y-%m-%d %H:%M").isoformat(timespec="minutes")
        except ValueError as error:
            raise ValueError("Укажите дату и время в формате ГГГГ-ММ-ДД ЧЧ:ММ.") from error
        if home == away:
            raise ValueError("Выберите две разные команды.")
        return self._change(
            "INSERT INTO matches (sport, starts, venue, home, away) VALUES (?, ?, ?, ?, ?)",
            (sport.strip(), starts, venue.strip(), home, away),
        )

    def matches(self):
        return self.db.execute("""
            SELECT m.id, m.starts, m.sport, m.venue, h.name, a.name, m.home_score, m.away_score
            FROM matches m
            JOIN teams h ON h.id = m.home
            JOIN teams a ON a.id = m.away
            ORDER BY m.starts, m.id
        """)

    def set_result(self, match, home, away):
        try:
            home, away = int(home), int(away)
        except ValueError as error:
            raise ValueError("Введите два целых неотрицательных числа.") from error
        if min(home, away) < 0 or max(home, away) > 999999:
            raise ValueError("Значение счёта должно быть от 0 до 999999.")
        self._change("UPDATE matches SET home_score = ?, away_score = ? WHERE id = ?", (home, away, match))

    def standings(self):
        # Каждая завершённая встреча добавляет по одной записи для каждой команды.
        rows = self.db.execute("""
            WITH results AS (
                SELECT home AS team, home_score AS scored, away_score AS conceded
                FROM matches WHERE home_score IS NOT NULL
                UNION ALL
                SELECT away, away_score, home_score FROM matches WHERE away_score IS NOT NULL
            )
            SELECT t.name, COUNT(r.team),
                   SUM(CASE WHEN r.scored > r.conceded THEN 1 ELSE 0 END),
                   SUM(CASE WHEN r.scored = r.conceded THEN 1 ELSE 0 END),
                   SUM(CASE WHEN r.scored < r.conceded THEN 1 ELSE 0 END),
                   COALESCE(SUM(r.scored), 0), COALESCE(SUM(r.conceded), 0),
                   SUM(CASE WHEN r.scored > r.conceded THEN 3 WHEN r.scored = r.conceded THEN 1 ELSE 0 END)
            FROM teams t LEFT JOIN results r ON r.team = t.id
            GROUP BY t.id, t.name
        """)
        return sorted(rows, key=lambda row: (-row[7], -(row[5] - row[6]), -row[5], row[0].casefold()))


class App:
    def __init__(self, root, schedule):
        self.root = root
        self.schedule = schedule
        root.title("Спартакиада университета")
        root.geometry("1040x580")
        root.minsize(920, 510)

        container = ttk.Frame(root, padding=18)
        container.pack(fill="both", expand=True)
        ttk.Label(container, text="Спартакиада университета", font=("Segoe UI", 20, "bold")).pack(anchor="w", pady=(0, 14))
        tabs = ttk.Notebook(container)
        tabs.pack(fill="both", expand=True)
        teams_tab = self.tab(tabs, "Команды")
        matches_tab = self.tab(tabs, "Матчи")
        standings_tab = self.tab(tabs, "Зачёт")

        team_form = ttk.Frame(teams_tab)
        team_form.pack(anchor="w", pady=(0, 12))
        self.team_name = self.entry(team_form, "Название команды", 25)
        self.faculty = self.entry(team_form, "Факультет", 25)
        ttk.Button(team_form, text="Добавить команду", command=self.add_team).pack(side="left", anchor="s")
        self.team_table = self.table(teams_tab, [("Команда", 260), ("Факультет", 330)])

        match_form = ttk.Frame(matches_tab)
        match_form.pack(anchor="w", pady=(0, 10))
        self.sport = self.entry(match_form, "Дисциплина", 16)
        self.starts = self.entry(match_form, "ГГГГ-ММ-ДД ЧЧ:ММ", 18)
        self.venue = self.entry(match_form, "Площадка", 14)
        self.home = self.entry(match_form, "Команда 1", 14, combo=True)
        self.away = self.entry(match_form, "Команда 2", 14, combo=True)
        ttk.Button(match_form, text="Добавить матч", command=self.add_match).pack(side="left", anchor="s")
        results_form = ttk.Frame(matches_tab)
        results_form.pack(anchor="w", pady=(0, 10))
        self.home_score = self.entry(results_form, "Счёт команды 1", 14)
        self.away_score = self.entry(results_form, "Счёт команды 2", 14)
        ttk.Button(results_form, text="Записать счёт выбранного матча", command=self.set_result).pack(side="left", anchor="s")
        self.match_table = self.table(matches_tab, [
            ("Начало", 135), ("Дисциплина", 125), ("Площадка", 125),
            ("Команда 1", 145), ("Команда 2", 145), ("Счёт", 90),
        ])
        ttk.Label(standings_tab, text="Победа — 3 очка, ничья — 1, поражение — 0.").pack(anchor="w", pady=(0, 8))
        self.standings_table = self.table(standings_tab, [
            ("Место", 60), ("Команда", 185), ("Игр", 55), ("Побед", 65),
            ("Ничьих", 65), ("Поражений", 85), ("Набрано", 75), ("Пропущено", 90), ("Очки", 65),
        ])
        self.status = tk.StringVar()
        ttk.Label(container, textvariable=self.status).pack(anchor="w", pady=(10, 0))
        self.refresh()

    @staticmethod
    def tab(tabs, label):
        tab = ttk.Frame(tabs, padding=12)
        tabs.add(tab, text=label)
        return tab

    @staticmethod
    def entry(parent, label, width, combo=False):
        field = ttk.Frame(parent)
        field.pack(side="left", padx=(0, 8))
        ttk.Label(field, text=label).pack(anchor="w")
        widget = ttk.Combobox(field, width=width, state="readonly") if combo else ttk.Entry(field, width=width)
        widget.pack(anchor="w", pady=(3, 0))
        return widget

    @staticmethod
    def table(parent, columns):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=tuple(range(len(columns))), show="headings", selectmode="browse")
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        for index, (label, width) in enumerate(columns):
            tree.heading(index, text=label)
            tree.column(index, width=width, minwidth=50, anchor="center")
        return tree

    def refresh(self):
        for tree in (self.team_table, self.match_table, self.standings_table):
            tree.delete(*tree.get_children())
        teams = self.schedule.teams()
        self.team_ids = {name: team_id for team_id, name, _ in teams}
        self.home["values"] = self.away["values"] = list(self.team_ids)
        for team_id, name, faculty in teams:
            self.team_table.insert("", "end", iid=str(team_id), values=(name, faculty))
        for match_id, starts, sport, venue, home, away, hscore, ascore in self.schedule.matches():
            score = "—" if hscore is None else f"{hscore} : {ascore}"
            self.match_table.insert("", "end", iid=str(match_id), values=(starts.replace("T", " "), sport, venue, home, away, score))
        for place, row in enumerate(self.schedule.standings(), start=1):
            self.standings_table.insert("", "end", values=(place, *row))

    def add_team(self):
        try:
            self.schedule.add_team(self.team_name.get(), self.faculty.get())
        except (ValueError, sqlite3.Error) as error:
            messagebox.showerror("Команды", str(error))
            return
        self.team_name.delete(0, "end")
        self.faculty.delete(0, "end")
        self.refresh()
        self.status.set("Команда добавлена.")

    def add_match(self):
        if self.home.get() not in self.team_ids or self.away.get() not in self.team_ids:
            messagebox.showerror("Матчи", "Зарегистрируйте и выберите две команды.")
            return
        try:
            self.schedule.add_match(
                self.sport.get(), self.starts.get(), self.venue.get(),
                self.team_ids[self.home.get()], self.team_ids[self.away.get()],
            )
        except (ValueError, sqlite3.Error) as error:
            messagebox.showerror("Матчи", str(error))
            return
        self.refresh()
        self.status.set("Матч добавлен в расписание.")

    def set_result(self):
        selected = self.match_table.selection()
        if not selected:
            messagebox.showerror("Матчи", "Выберите матч в расписании.")
            return
        try:
            self.schedule.set_result(int(selected[0]), self.home_score.get(), self.away_score.get())
        except (ValueError, sqlite3.Error) as error:
            messagebox.showerror("Матчи", str(error))
            return
        self.home_score.delete(0, "end")
        self.away_score.delete(0, "end")
        self.refresh()
        self.match_table.selection_set(selected)
        self.status.set("Счёт записан. Зачёт обновлён.")


def load_demo(schedule):
    north = schedule.add_team("Север", "Информационных технологий")
    east = schedule.add_team("Восток", "Экономики")
    vector = schedule.add_team("Вектор", "Управления")
    first = schedule.add_match("Волейбол", "2026-10-10 10:00", "Зал 1", north, east)
    second = schedule.add_match("Мини-футбол", "2026-10-10 12:00", "Зал 2", east, vector)
    schedule.add_match("Волейбол", "2026-10-11 10:00", "Зал 1", vector, north)
    schedule.set_result(first, "2", "0")
    schedule.set_result(second, "1", "1")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Показать пример на вымышленных данных в памяти")
    parser.add_argument("--db", type=Path, default=Path(__file__).with_suffix(".sqlite3"), help="Путь к локальной базе")
    args = parser.parse_args()
    schedule = Schedule(":memory:" if args.demo else args.db)
    if args.demo:
        load_demo(schedule)
    root = tk.Tk()
    App(root, schedule)
    try:
        root.mainloop()
    finally:
        schedule.db.close()


if __name__ == "__main__":
    main()
