# Construit data.json : statistiques, calendrier, blessures NBA et ajustements
import io, json, re, unicodedata, datetime, urllib.request
from zoneinfo import ZoneInfo
import maj

MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
ESPN = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"

def cle(s):
    s = unicodedata.normalize("NFKD", s.lower())
    return re.sub(r"\b(jr|sr|ii|iii)\b|[^a-z]", "", s)

def blessures(nba):
    with urllib.request.urlopen(urllib.request.Request(ESPN, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        equipes = json.load(r)["injuries"]
    codes = {cle(v): k for k, v in nba["teams"].items()}
    noms = {cle(p["n"]): p["n"] for p in nba["players"]}
    inj = {}
    for e in equipes:
        t = codes.get(cle(e["displayName"]))
        if not t:
            continue
        for x in e["injuries"]:
            nom = x["athlete"]["displayName"]
            s = {"Out": "O", "Day-To-Day": "Q", "Questionable": "Q", "Doubtful": "Q", "Probable": "P"}.get(x["status"])
            if s:
                inj.setdefault(t, []).append([noms.get(cle(nom), nom), s, ""])
    if not inj:
        raise ValueError("liste de blessures vide")
    return inj

def ajuster(nba):
    b = maj.lire(maj.NBA + "espn_nba_player_boxscores/player_box_2027.csv")
    b = b[(b.season_type == 2) & (b.minutes > 0)].copy()
    b["d"] = b.game_date.astype(str).str[:10]
    # défense : 10 derniers matchs, par poste, effet réduit de moitié
    last = {t: set(sorted(g.d.unique())[-10:]) for t, g in b.groupby("opponent_team_abbreviation")}
    r = b[[d in last[t] for t, d in zip(b.opponent_team_abbreviation, b.d)]]
    nba["drec"] = {}
    for pos in "GFC":
        x = r[r.athlete_position_abbreviation == pos]
        a = x.groupby(["opponent_team_abbreviation", "game_id"])[["points", "assists", "rebounds"]].sum().groupby(level=0).mean()
        f = (1 + (a / a.mean() - 1) / 2).clip(.9, 1.1).round(3)
        nba["drec"][pos] = {t: v.tolist() for t, v in f.iterrows()}
    # coéquipiers absents avec au moins 20 minutes de moyenne
    nba["adj"] = {}
    for t, liste in nba["inj"].items():
        tb = b[b.team_abbreviation == t]
        out = {}
        for nom, s, _ in liste:
            g = tb[tb.athlete_display_name == nom]
            if s == "O" and len(g) and g.minutes.mean() >= 20:
                out[nom] = set(g.d)
        for p in nba["players"]:
            keys = [k for k in out if k != p["n"]]
            if p["t"] != t or not keys:
                continue
            mine = set(tb[tb.athlete_display_name == p["n"]].d)
            jours = [x[0] for x in p["log"] if x[0] in mine]
            nba["adj"][p["n"]] = {"abs": [[k, sum(d not in out[k] for d in jours)] for k in keys],
                                  "miss": {d: round(sum(d not in out[k] for k in keys) / len(keys), 3) for d in jours}}

def main():
    now = datetime.datetime.now(ZoneInfo("America/Toronto"))
    maj.AUJ = now.date().isoformat()
    nba = maj.basket()
    try:
        nba["inj"], ok = blessures(nba), True
    except Exception as e:
        print("::warning::Blessures indisponibles :", e)
        nba["inj"], ok = {}, False
    ajuster(nba)
    d = {"maj": f"{now.day} {MOIS[now.month - 1]} {now.year}", "iso": maj.AUJ, "heure": now.strftime("%H h %M"),
         "blessures": ok, "L": {"Basketball": nba, "Soccer": maj.soccer()}}
    try:  # sélection relevée à la main, affichée seulement le jour même
        with open("picks.json", encoding="utf-8") as f:
            d["picks"] = json.load(f)
    except (OSError, ValueError) as e:
        print("::warning::Sélection non chargée :", e)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))

if __name__ == "__main__":
    main()
