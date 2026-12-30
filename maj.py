# Repère Stats : télécharge les données et reconstruit RepereStats.html
import io, json, datetime, pathlib, urllib.request, urllib.error
import pandas as pd

ICI = pathlib.Path(__file__).resolve().parent
NBA = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
FPL = "https://raw.githubusercontent.com/olbauday/FPL-Core-Insights/main/data/2026-2027/"
AUJ = datetime.date.today().isoformat()

def lire(url):
    with urllib.request.urlopen(url.replace(" ", "%20"), timeout=90) as r:
        return pd.read_csv(io.BytesIO(r.read()), low_memory=False)

def classement(x, col):
    m = x.groupby(["opp", "match"])[col].sum().groupby("opp").mean().sort_values(kind="stable")
    return {t: i + 1 for i, t in enumerate(m.index)}

def prochains(games):
    n = {}
    for g in games:
        for t, o, h in ((g["h"], g["a"], 1), (g["a"], g["h"], 0)):
            n.setdefault(t, {"o": o, "h": h, "d": g["d"]})
    return n

def basket():
    b = lire(NBA + "espn_nba_player_boxscores/player_box_2027.csv")
    noms = dict(zip(b.team_abbreviation, b.team_display_name))
    b = b[(b.season_type == 2) & (b.minutes > 0) & b.athlete_position_abbreviation.isin(["G", "F", "C"])]
    cols = ["points", "assists", "rebounds", "three_point_field_goals_made", "steals", "blocks", "turnovers",
            "minutes", "free_throws_made", "field_goals_made", "fouls", "field_goals_attempted"]
    b = b.fillna({c: 0 for c in cols}).rename(columns={"game_id": "match", "opponent_team_abbreviation": "opp"})
    joueurs = []
    for _, g in b.sort_values("game_date", ascending=False).groupby("athlete_id", sort=False):
        a = g.iloc[0]
        log = [[str(r.game_date)[:10], int(r.home_away == "home"), r.opp, [int(getattr(r, c)) for c in cols]]
               for r in g.head(20).itertuples()]
        joueurs.append({"n": a.athlete_display_name, "t": a.team_abbreviation, "p": a.athlete_position_abbreviation, "log": log})
    s = lire(NBA + "espn_nba_schedules/nba_schedule_2027.csv")
    s = s[(s.season_type == 2) & (s.status_type_name == "STATUS_SCHEDULED") & (s.game_date.astype(str).str[:10] >= AUJ)
          & s.home_abbreviation.isin(noms) & s.away_abbreviation.isin(noms)].sort_values("date").head(60)
    games = [{"d": str(r.game_date)[:10], "h": r.home_abbreviation, "a": r.away_abbreviation} for r in s.itertuples()]
    return {"players": sorted(joueurs, key=lambda p: p["n"]), "teams": noms, "n": len(noms), "games": games,
            "next": prochains(games), "def": {p: classement(b[b.athlete_position_abbreviation == p], "points") for p in "GFC"},
            "stats": ["Points", "Passes décisives (assists)", "Rebonds", "Tirs de 3", "Interceptions", "Contres",
                      "Balles perdues", "Minutes", "Lancers francs", "Tirs réussis", "Fautes", "Tirs tentés"],
            "pos": {"G": "Arrière", "F": "Ailier", "C": "Pivot"}}

def soccer():
    code = lambda v: str(int(float(v)))
    equipes = lire(FPL + "teams.csv")
    noms = {code(c): n for c, n in zip(equipes.code, equipes["name"])}
    matchs, stats, avenir = {}, [], []
    for j in range(1, 39):
        d = FPL + f"By Gameweek/GW{j}/"
        try:
            f = lire(d + "fixtures.csv")
        except urllib.error.HTTPError:
            continue
        f = f[f.tournament == "prem"]
        finis = f.finished.astype(str).str.lower() == "true"
        for r, fini in zip(f.itertuples(), finis):
            date = str(r.kickoff_time)[:10]
            h, a = code(r.home_team), code(r.away_team)
            if fini:
                matchs[r.match_id] = (date, h, a)
            elif date >= AUJ:
                avenir.append({"d": date, "h": h, "a": a})
        if finis.any():
            stats.append(lire(d + "playermatchstats.csv"))
        if len(avenir) >= 20:
            break
    m = pd.concat(stats).drop_duplicates(["player_id", "match_id"])
    m = m[m.match_id.isin(matchs) & (m.minutes_played > 0)]
    cols = ["goals", "assists", "total_shots", "shots_on_target", "chances_created", "touches_opposition_box",
            "minutes_played", "tackles", "interceptions", "fouls_committed", "was_fouled", "saves"]
    m = m.fillna({c: 0 for c in cols})
    fiches = lire(FPL + "players.csv").set_index("player_id")
    etat = lire(FPL + "playerstats.csv").sort_values("gw").groupby("id").tail(1).set_index("id")
    POS = {"Goalkeeper": "G", "Defender": "D", "Midfielder": "M", "Forward": "A"}
    joueurs, inj, contre = [], {}, []
    for pid, g in m.groupby("player_id"):
        if pid not in fiches.index or fiches.loc[pid].position not in POS:
            continue
        a = fiches.loc[pid]
        eq, pos = code(a.team_code), POS[a.position]
        st = etat.loc[pid] if pid in etat.index else None
        if st is not None and st.status == "u":
            continue
        nom = f"{a.first_name} {a.second_name}"
        nom = nom if len(nom) <= 26 else a.web_name
        log = []
        for r in g.itertuples():
            date, h, ext = matchs[r.match_id]
            if eq not in (h, ext):
                continue
            opp = ext if eq == h else h
            v = [int(getattr(r, c)) for c in cols]
            log.append([date, int(eq == h), opp, v])
            contre.append({"pos": pos, "opp": opp, "match": r.match_id, "v": v[11] if pos == "G" else v[2]})
        if not log:
            continue
        joueurs.append({"n": nom, "t": eq, "p": pos, "log": sorted(log, reverse=True)[:20]})
        if st is not None and st.status in ("i", "s", "d"):
            inj.setdefault(eq, []).append([nom, "Q" if st.status == "d" else "O", "suspendu" if st.status == "s" else ""])
    c = pd.DataFrame(contre)
    games = sorted(avenir, key=lambda x: x["d"])
    return {"players": sorted(joueurs, key=lambda p: p["n"]), "teams": noms, "n": 20, "games": games,
            "next": prochains(games), "inj": inj, "def": {p: classement(c[c.pos == p], "v") for p in "GDMA"},
            "stats": ["Buts", "Passes décisives", "Tirs", "Tirs cadrés", "Occasions créées", "Touches dans la surface",
                      "Minutes", "Tacles", "Interceptions", "Fautes", "Fautes subies", "Arrêts"],
            "pos": {"G": "Gardien", "D": "Défenseur", "M": "Milieu", "A": "Attaquant"}}

def main():
    print("Téléchargement des données (1 à 2 minutes)...")
    data = {"maj": datetime.datetime.now().strftime("%Y-%m-%d à %H:%M"),
            "L": {"Basketball": basket(), "Soccer": soccer()}}
    modele = (ICI / "modele.html").read_text(encoding="utf-8")
    texte = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    tmp = ICI / "RepereStats.tmp"
    tmp.write_text(modele.replace("/*DONNEES*/null", texte), encoding="utf-8")
    tmp.replace(ICI / "RepereStats.html")
    print("Terminé :", ICI / "RepereStats.html")

if __name__ == "__main__":
    main()
