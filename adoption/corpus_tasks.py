"""Forty more everyday prompts for the scoreboard corpus, on top of tasks.py's twenty.

Each task is (name, prompt, setup). setup(dir) writes seeded fixture files. As in tasks.py, prompts
never mention Flint, Python or speed. Some fixtures carry real-world non-ASCII text (names, places,
reviews), because that is what programs meet in practice.
"""
import json
import random

from tasks import write

# Fixture size multiplier: 1 gives the files the agents saw; corpus.py measure raises it to time programs
# on inputs where the work, not interpreter startup, dominates.
SCALE = 1

FIRST = ["José", "Zoë", "Łukasz", "Søren", "Amélie", "Björn", "Chloé", "Dmitri", "Emma", "Fatima", "Günther",
         "Hiroshi", "Inés", "Jürgen", "Kofi", "Liam", "María", "Noah", "Olivia", "Priya", "Raúl", "Sofía", "Tomás",
         "Wei", "Yuki", "Zoltán", "Ana", "Ben", "Chen", "David"]
LAST = ["García", "Müller", "Nowak", "Øvergård", "Dubois", "Johansson", "Lefèvre", "Ivanov", "Smith", "Khan",
        "Schröder", "Tanaka", "Muñoz", "Weiß", "Mensah", "O'Brien", "Hernández", "Brown", "Wilson", "Patel",
        "Pérez", "López", "Silva", "Wang", "Satō", "Kovács", "Costa", "Lee", "Zhang", "Taylor"]
COUNTRIES = ["Spain", "Germany", "Poland", "Norway", "France", "Sweden", "Japan", "Ghana", "Mexico", "India",
             "Hungary", "Brazil", "China", "United Kingdom", "Côte d'Ivoire", "Türkiye"]
CITIES = ["Zürich", "São Paulo", "Kraków", "Malmö", "Montréal", "Reykjavík", "München", "Bogotá", "Göteborg",
          "Łódź", "Córdoba", "İstanbul", "Århus", "Düsseldorf", "Nice", "Porto", "Lyon", "Oslo", "Kyoto", "Accra"]
WORDS = ("time year people way day man thing woman life child world school state family student group country "
         "problem hand part place case week company system program question work government number night point "
         "home water room mother area money story fact month lot right study book eye job word business issue "
         "side kind head house service friend father power hour game line end member law car city community name "
         "president team minute idea kid body information back parent face others level office door health person "
         "art war history party result change morning reason research girl guy moment air teacher force education").split()


def person(r):
    return f"{r.choice(FIRST)} {r.choice(LAST)}"


def sentence(r, n=12):
    return " ".join(r.choice(WORDS) for _ in range(n)).capitalize() + "."


# --- text processing -------------------------------------------------------------------------------

def setup_customers(d):
    r = random.Random(101)
    rows = ["id,name,email,country,signup_date,lifetime_value"]
    for i in range(20000 * SCALE):
        f, l = r.choice(FIRST), r.choice(LAST)
        rows.append(f"{i},{f} {l},{f.lower()}.{i}@example.com,{r.choice(COUNTRIES)},"
                    f"2026-{r.randrange(1, 13):02d}-{r.randrange(1, 29):02d},{r.uniform(0, 3000):.2f}")
    write(d, "customers.csv", "\n".join(rows) + "\n")


def setup_reviews(d):
    r = random.Random(102)
    pos = {"en": ["great", "clean", "friendly", "lovely"], "fr": ["très", "propre", "sympathique", "génial"],
           "de": ["schön", "sauber", "freundlich", "großartig"], "es": ["limpio", "amable", "excelente", "bonita"]}
    neg = {"en": ["dirty", "noisy", "rude", "slow"], "fr": ["sale", "bruyant", "désagréable", "cher"],
           "de": ["schmutzig", "laut", "unhöflich", "teuer"], "es": ["sucio", "ruidoso", "maleducado", "caro"]}
    filler = {"en": "the room was and staff".split(), "fr": "la chambre était et le personnel".split(),
              "de": "das Zimmer war und das Personal".split(), "es": "la habitación era y el personal".split()}
    lines = []
    for i in range(15000 * SCALE):
        lang = r.choice(list(pos))
        stars = r.randrange(1, 6)
        bag = pos[lang] if stars >= 4 else neg[lang] if stars <= 2 else pos[lang] + neg[lang]
        words = [r.choice(filler[lang] + bag) for _ in range(r.randrange(6, 20))]
        lines.append(f"{lang}\t{stars}\t{r.choice(CITIES)}\t{' '.join(words).capitalize()}.")
    write(d, "reviews.tsv", "lang\tstars\thotel_city\ttext\n" + "\n".join(lines) + "\n")


def setup_slugs(d):
    r = random.Random(103)
    extra = ["Café", "Crème brûlée", "Ångström", "Naïve", "Déjà vu", "Smörgåsbord", "Jalapeño", "Über", "Façade",
             "Piñata", "Résumé", "Zürich", "São Paulo", "Mañana", "Fiancée", "Coöperation", "Straße", "Œuvre"]
    titles = []
    for _ in range(5000 * SCALE):
        parts = [r.choice(WORDS + extra).title() for _ in range(r.randrange(3, 9))]
        if r.random() < 0.3:
            parts.insert(r.randrange(len(parts)), r.choice(["&", "—", "–", ":", "!", "?", "(2026)", "#1", "100%"]))
        titles.append(" ".join(parts))
    titles += titles[:200]  # some repeats, so slugs collide
    r.shuffle(titles)
    write(d, "titles.txt", "\n".join(titles) + "\n")




def setup_cipher(d):
    r = random.Random(105)
    text = " ".join(sentence(r, r.randrange(8, 20)) for _ in range(3000 * SCALE)).upper()
    k = 17
    enc = "".join(chr((ord(c) - 65 + k) % 26 + 65) if c.isalpha() else c for c in text)
    write(d, "secret.txt", enc + "\n")


def setup_toc(d):
    r = random.Random(106)
    heads = ["Installation", "Configuración", "Überblick", "Getting started", "API reference", "FAQ", "Déploiement",
             "Troubleshooting", "Contributing", "License", "Changelog", "Sécurité", "Performance tuning", "Ç'est fini"]
    out = ["# Project Handbook", ""]
    for _ in range(1500 * SCALE):
        lvl = r.choice([2, 2, 3, 3, 3, 4])
        h = r.choice(heads) + ("" if r.random() < 0.6 else f" {r.randrange(1, 50)}")
        out += ["#" * lvl + " " + h, "", sentence(r), "", "```", "# not a heading", "```", ""]
    write(d, "HANDBOOK.md", "\n".join(out) + "\n")




def setup_exprs(d):
    r = random.Random(108)

    def expr(depth):
        if depth == 0 or r.random() < 0.3:
            return str(r.randrange(1, 100))
        op = r.choice("+-*/")
        e = f"{expr(depth - 1)} {op} {expr(depth - 1)}"
        return f"({e})" if r.random() < 0.5 else e
    write(d, "exprs.txt", "\n".join(expr(6) for _ in range(20000 * SCALE)) + "\n")


def setup_json(d):
    r = random.Random(109)

    def val(depth):
        k = r.random()
        if depth == 0 or k < 0.3:
            return r.choice([r.randrange(-1000, 1000), round(r.uniform(-1e3, 1e3), 3), True, False, None,
                             r.choice(CITIES), "line\nbreak", 'quote "here"'])
        if k < 0.65:
            return [val(depth - 1) for _ in range(r.randrange(0, 6))]
        return {f"{r.choice(WORDS)}_{i}": val(depth - 1) for i in range(r.randrange(0, 6))}
    write(d, "config.json", json.dumps({"services": [val(6) for _ in range(300 * SCALE)], "owner": "Zoë Müller"},
                                       ensure_ascii=False, indent=2) + "\n")




def setup_roman(d):
    r = random.Random(111)
    vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
            (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]

    def rom(n):
        s = ""
        for v, t in vals:
            while n >= v:
                s, n = s + t, n - v
        return s
    lines = [rom(r.randrange(1, 4000)) for _ in range(50000 * SCALE)]
    for _ in range(300):
        lines[r.randrange(len(lines))] = r.choice(["IIII", "VV", "IC", "MMMM", "XM", "ABC", "IIX", "LL", ""])
    write(d, "roman.txt", "\n".join(lines) + "\n")


# --- data wrangling ---------------------------------------------------------------------------------

def setup_library(d):
    r = random.Random(112)
    books = ["isbn,title,author,copies"]
    for i in range(3000):
        books.append(f"978{r.randrange(10**9, 10**10)},{' '.join(r.choice(WORDS).title() for _ in range(3))},"
                     f"{person(r)},{r.randrange(1, 5)}")
    write(d, "books.csv", "\n".join(books) + "\n")
    loans = ["loan_id,isbn,member,borrowed,returned"]
    isbns = [b.split(",")[0] for b in books[1:]]
    for i in range(40000 * SCALE):
        m, day = r.randrange(1, 12), r.randrange(1, 29)
        ret = "" if r.random() < 0.15 else f"2026-{min(12, m + r.randrange(0, 2)):02d}-{r.randrange(1, 29):02d}"
        loans.append(f"L{i},{r.choice(isbns)},{person(r)},2026-{m:02d}-{day:02d},{ret}")
    write(d, "loans.csv", "\n".join(loans) + "\n")




def setup_grades(d):
    r = random.Random(114)
    courses = ["Mathematics", "Physics", "Literature", "History", "Chemistry", "Música", "Français", "Economics"]
    rows = ["student,course,assignment,score,max_score"]
    students = sorted({person(r) for _ in range(900 * SCALE)})
    for s in students:
        for c in r.sample(courses, r.randrange(3, 7)):
            base = r.gauss(72, 12)
            for a in range(r.randrange(4, 10)):
                mx = r.choice([10, 20, 50, 100])
                rows.append(f"{s},{c},A{a + 1},{max(0, min(mx, round(base / 100 * mx + r.gauss(0, mx / 10))))},{mx}")
    write(d, "grades.csv", "\n".join(rows) + "\n")


def setup_payroll(d):
    r = random.Random(115)
    emps = [(f"E{i:03d}", person(r), round(r.uniform(15, 60), 2)) for i in range(300 * SCALE)]
    write(d, "employees.csv", "id,name,hourly_rate\n" + "\n".join(f"{a},{b},{c}" for a, b, c in emps) + "\n")
    rows = ["employee_id,date,clock_in,clock_out"]
    for e, _, _ in emps:
        for day in range(1, 29):
            if r.random() < 0.75:
                start = r.randrange(6 * 60, 11 * 60)
                end = start + r.randrange(4 * 60, 12 * 60)
                rows.append(f"{e},2026-11-{day:02d},{start // 60:02d}:{start % 60:02d},{end // 60:02d}:{end % 60:02d}")
    write(d, "timesheets.csv", "\n".join(rows) + "\n")




def setup_meetings(d):
    r = random.Random(117)
    people = sorted({r.choice(FIRST) for _ in range(40)})[:8]
    lines = []
    for p in people:
        for day in ["Mon", "Tue", "Wed", "Thu", "Fri"]:
            for _ in range(r.randrange(2, 6)):
                s = r.randrange(9 * 4, 17 * 4) * 15
                e = s + r.choice([30, 45, 60, 90])
                lines.append(f"{p} {day} {s // 60:02d}:{s % 60:02d}-{e // 60:02d}:{e % 60:02d}")
    r.shuffle(lines)
    write(d, "busy.txt", "\n".join(lines) + "\n")


def setup_tsp(d):
    r = random.Random(118)
    rows = ["city,x,y"] + [f"{r.choice(CITIES)}-{i},{r.uniform(0, 1000):.3f},{r.uniform(0, 1000):.3f}" for i in range(1500)]
    write(d, "cities.csv", "\n".join(rows) + "\n")




def setup_latency(d):
    r = random.Random(120)
    write(d, "latency.txt", "\n".join(f"{r.lognormvariate(4, 0.6):.2f}" for _ in range(300000 * SCALE)) + "\n")


def setup_invoices(d):
    r = random.Random(121)
    vat = {"Germany": 19, "France": 20, "Spain": 21, "Poland": 23, "Norway": 25, "Sweden": 25, "Hungary": 27}
    customers = [{"id": i, "name": person(r), "country": r.choice(list(vat)), "city": r.choice(CITIES)} for i in range(400)]
    orders = [{"order": f"O-{i}", "customer": r.randrange(400),
               "lines": [{"item": r.choice(WORDS), "qty": r.randrange(1, 9), "price": round(r.uniform(1, 200), 2)}
                         for _ in range(r.randrange(1, 6))]} for i in range(6000 * SCALE)]
    write(d, "customers.json", json.dumps(customers, ensure_ascii=False, indent=1) + "\n")
    write(d, "orders.json", json.dumps(orders, ensure_ascii=False) + "\n")
    write(d, "vat_rates.json", json.dumps(vat) + "\n")




# --- simulations ------------------------------------------------------------------------------------

def setup_none(d):
    pass


def setup_bodies(d):
    write(d, "bodies.csv", "name,mass,x,y,vx,vy\nSun,1.0,0,0,0,0\nMercury,1.66e-7,0.387,0,0,1.607\n"
                          "Venus,2.45e-6,0.723,0,0,1.176\nEarth,3.0e-6,1.0,0,0,1.0\nMars,3.23e-7,1.524,0,0,0.810\n")


def setup_forest(d):
    r = random.Random(123)
    write(d, "forest.txt", "\n".join("".join("T" if r.random() < 0.55 else "." for _ in range(400)) for _ in range(400)) + "\n")


# --- graphs and search ------------------------------------------------------------------------------

def setup_routes(d):
    r = random.Random(124)
    airports = ["LHR", "CDG", "FRA", "AMS", "MAD", "BCN", "FCO", "ZRH", "VIE", "CPH", "OSL", "ARN", "HEL", "WAW",
                "PRG", "BUD", "IST", "ATH", "LIS", "DUB", "EDI", "MUC", "BER", "BRU", "GVA"] + \
        [f"X{i:02d}" for i in range(300 * SCALE)]
    rows = ["from,to,price,airline"]
    for a in airports:
        for b in r.sample(airports, 8):
            if a != b:
                rows.append(f"{a},{b},{r.randrange(30, 600)},{r.choice(['Lufthansa', 'Iberia', 'SAS', 'Ryanair', 'LOT', 'Aegean'])}")
    write(d, "routes.csv", "\n".join(rows) + "\n")


def setup_ladder(d):
    r = random.Random(125)
    words = {"stone", "money", "store", "shore", "shone", "phone", "prone", "drone", "drove", "grove", "stove",
             "stole", "stale", "shale", "whale", "while", "white", "write", "money", "honey", "hones", "tones",
             "tons", "bones", "boney", "cones", "coney", "mones", "monks", "stoke", "spoke", "smoke", "smote"}
    letters = "etaoinshrdlucmfwypvbgk"
    while len(words) < 12000:
        words.add("".join(r.choice(letters) for _ in range(5)))
    write(d, "words5.txt", "\n".join(sorted(w for w in words if len(w) == 5)) + "\n")


def setup_islands(d):
    r = random.Random(126)
    n = 600
    g = [["~"] * n for _ in range(n)]
    for _ in range(900):
        y, x = r.randrange(n), r.randrange(n)
        for _ in range(r.randrange(5, 200)):
            g[y][x] = "#"
            y = min(n - 1, max(0, y + r.choice((-1, 0, 1))))
            x = min(n - 1, max(0, x + r.choice((-1, 0, 1))))
    write(d, "map.txt", "\n".join("".join(row) for row in g) + "\n")




def setup_friends(d):
    r = random.Random(128)
    users = sorted({person(r) for _ in range(3000 * SCALE)})
    rows = ["user,friend"]
    for u in users:
        for v in r.sample(users, r.randrange(2, 12)):
            if u != v:
                rows.append(f"{u},{v}")
    write(d, "friends.csv", "\n".join(rows) + "\n")


def setup_seqs(d):
    r = random.Random(129)
    out = []
    for i in range(40):
        out.append(f">seq{i + 1} sample from {r.choice(CITIES)}")
        out.append("".join(r.choice("ACGT") for _ in range(r.randrange(600, 900))))
    write(d, "seqs.fasta", "\n".join(out) + "\n")


def setup_typos(d):
    r = random.Random(130)
    vocab = sorted({w for w in WORDS} | {"".join(r.choice("abcdefghijklmnoprstuvw") for _ in range(r.randrange(4, 9)))
                                        for _ in range(15000)})
    write(d, "dictionary.txt", "\n".join(vocab) + "\n")
    typos = []
    for _ in range(600):
        w = list(r.choice(vocab))
        i = r.randrange(len(w))
        op = r.randrange(3)
        if op == 0:
            w[i] = r.choice("abcdefghijklmnopqrstuvwxyz")
        elif op == 1:
            del w[i]
        else:
            w.insert(i, r.choice("aeiou"))
        typos.append("".join(w))
    write(d, "typos.txt", "\n".join(typos) + "\n")


def setup_hands(d):
    r = random.Random(131)
    deck = [v + s for v in "23456789TJQKA" for s in "CDHS"]
    write(d, "poker.txt", "\n".join(" ".join(r.sample(deck, 10)) for _ in range(20000 * SCALE)) + "\n")


# --- algorithms -------------------------------------------------------------------------------------

def setup_stream(d):
    r = random.Random(132)
    write(d, "stream.txt", "\n".join(str(r.randrange(-10**6, 10**6)) for _ in range(200000 * SCALE)) + "\n")


def setup_book(d):
    r = random.Random(133)
    write(d, "book.txt", "\n".join(sentence(r, r.randrange(5, 18)) for _ in range(30000 * SCALE)) + "\nÉpilogue — fin.\n")


def setup_matrix(d):
    r = random.Random(134)
    for name in ("a", "b"):
        write(d, f"matrix_{name}.txt", "\n".join(" ".join(str(r.randrange(-9, 10)) for _ in range(250)) for _ in range(250)) + "\n")


def setup_nums(d):
    r = random.Random(135)
    write(d, "nums.txt", "\n".join(str(r.randrange(10**9)) for _ in range(200000 * SCALE)) + "\n")




def setup_ratelimit(d):
    r = random.Random(137)
    rows = []
    t = 0.0
    clients = [f"{r.randrange(1, 255)}.{r.randrange(255)}.{r.randrange(255)}.{r.randrange(255)}" for _ in range(300)]
    for _ in range(60000 * SCALE):
        t += r.expovariate(400)
        rows.append(f"{t:.4f} {r.choice(clients) if r.random() > 0.1 else clients[7]} GET /api/{r.choice(WORDS)}")
    write(d, "requests.log", "\n".join(rows) + "\n")


def setup_project(d):
    r = random.Random(138)
    for i in range(600 * SCALE):
        parts = [r.choice(["src", "docs", "assets", "tests", "build", "vendor", "données", "résumés"])]
        parts += [r.choice(WORDS) for _ in range(r.randrange(0, 3))]
        write(d, "project/" + "/".join(parts) + f"/file{i}.{r.choice(['txt', 'bin', 'md', 'py', 'json'])}",
              bytes([r.randrange(256)]) * (int(r.expovariate(1 / 3000)) + 1))


def setup_texts(d):
    r = random.Random(139)
    for i in range(15):
        body = "\n".join(sentence(r) + (" Ça va? Ünïcödé ✓" if r.random() < 0.05 else "") for _ in range(r.randrange(500, 3000) * SCALE))
        write(d, f"texts/doc{i:02d}.txt", body + "\n")


TASKS = [
    # text processing
    ("customers", "customers.csv is our customer export. For each country, show how many customers we have, their "
                  "average lifetime value, and the three most common first names.", setup_customers),
    ("reviews", "reviews.tsv has hotel reviews in a few languages. For each language, show the average star rating "
                "and the ten most frequent words in reviews with 4 or 5 stars, and which hotel city has the best "
                "average rating.", setup_reviews),
    ("slugs", "Turn every title in titles.txt into a URL slug (lowercase, accents removed so 'Café' becomes 'cafe', "
              "hyphens between words, no punctuation). Slugs must be unique, so add -2, -3 and so on for repeats. "
              "Write them to slugs.txt, one per line, in the same order.", setup_slugs),
    ("cipher", "secret.txt was encrypted with a simple Caesar shift. Crack it without me telling you the key: work "
               "out the key from letter frequencies, decrypt it to plain.txt, and show me the first 200 characters.",
     setup_cipher),
    ("toc", "Generate a table of contents for HANDBOOK.md: one nested bullet per heading with a working GitHub-style "
            "anchor link (lowercase, spaces to hyphens, punctuation dropped, -1/-2 suffixes for duplicate headings). "
            "Ignore lines inside code fences. Write it to TOC.md.", setup_toc),
    ("calc", "exprs.txt has one arithmetic expression per line with + - * / and parentheses. Write a little "
             "calculator that evaluates them with correct precedence, without using eval, and print the sum of all "
             "results rounded to 4 decimals. Division by zero should be reported, not crash.", setup_exprs),
    ("jsonparse", "Write a small JSON parser yourself (don't use a json library) and use it on config.json: print how "
                  "many values of each type it contains and the maximum nesting depth.", setup_json),
    ("roman", "roman.txt has one Roman numeral per line. Convert each one to a number, flag the invalid ones (not "
              "in canonical form, or not a numeral at all), and print the sum of the valid ones and the number of "
              "invalid lines.", setup_roman),
    # data wrangling
    ("library", "books.csv and loans.csv are our library's records. As of 2026-12-01, loans are due 21 days after "
                "borrowing and fines are 25 cents per day late (returned late or still out). Show the 10 members "
                "with the biggest fines and the total fines owed.", setup_library),
    ("grades", "grades.csv has every student's assignment scores per course. Compute each student's percentage per "
               "course, a letter grade (A >= 90, B >= 80, C >= 70, D >= 60, else F), the top 3 students per course, "
               "and the grade distribution per course.", setup_grades),
    ("payroll", "Using employees.csv and timesheets.csv, compute everyone's pay for November: hours past 40 in a "
                "week (weeks start Monday) are paid at 1.5x. Write payroll.csv with name, regular hours, overtime "
                "hours and pay, and tell me the total payroll.", setup_payroll),
    ("meetings", "busy.txt lists when each person on my team is busy this week (9:00-17:00 working hours). Find every "
                 "slot of at least 30 minutes when all of them are free, per day.", setup_meetings),
    ("tour", "cities.csv has 1500 cities with x,y coordinates. Find a short round trip that visits every city once "
             "(it doesn't have to be optimal, but make it good) and tell me its length.", setup_tsp),
    ("latency", "latency.txt has one response time in ms per line. Show p50, p90, p99 and max, and draw a text "
                "histogram with 20 buckets in the terminal.", setup_latency),
    ("invoices", "Using customers.json, orders.json and vat_rates.json, generate a plain-text invoice per customer "
                 "into ./invoices/ (customer name, each order and line, net, VAT, gross), and tell me the total gross "
                 "revenue per country.", setup_invoices),
    # simulations
    ("epidemic", "Simulate an epidemic on a 300x300 grid of people for 200 days with a fixed random seed: each day an "
                 "infected person infects each of their 4 neighbours with probability 0.2 and recovers after 7 days "
                 "(then immune). Start with 5 infected people in the middle. Report the peak number infected, the day "
                 "of the peak and how many people never got infected.", setup_none),
    ("orbits", "bodies.csv has the Sun and four planets (mass in solar masses, positions in AU, velocities in units "
               "where G=1). Simulate their orbits for 200,000 time steps of 0.0001 with a symplectic integrator and "
               "report the relative drift in total energy and Earth's final position.", setup_bodies),
    ("bank", "Simulate a bank with 3 tellers for 200,000 customers with a fixed random seed: arrivals are Poisson at "
             "2.5 per minute and service times are exponential with a mean of 1.1 minutes. Report the average and "
             "95th percentile wait and the teller utilisation.", setup_none),
    ("forest", "forest.txt is a 400x400 forest (T = tree, . = empty). Set fire to the leftmost column; fire spreads to "
               "the 4 neighbouring trees each step. How many steps until it burns out, and what fraction of trees "
               "burned?", setup_forest),
    ("dice", "Exactly what is the probability distribution of the sum of the best 3 of 6 six-sided dice? Print every "
             "possible sum with its probability as a fraction and as a percentage.", setup_none),
    # graphs and search
    ("flights", "routes.csv lists direct flights with prices. Find the cheapest way to get from every airport to LHR, "
                "printing the price and the route for the 10 most expensive ones.", setup_routes),
    ("ladder", "Using the five-letter words in words5.txt, find the shortest word ladder from 'stone' to 'money' "
               "(change one letter at a time, every step a real word), and how many words are reachable from "
               "'stone' at all.", setup_ladder),
    ("islands", "map.txt is a map where # is land and ~ is water. Count the islands (connected horizontally or "
                "vertically), and tell me the size of the 5 largest.", setup_islands),
    ("queens", "How many ways can you place N queens on an NxN board so no two attack each other, for N from 1 to "
               "12?", setup_none),
    ("friends", "friends.csv lists who follows whom. Treat it as friendships (either direction). For each of the "
                "first 20 users alphabetically, recommend the 3 people with the most mutual friends who aren't "
                "already friends with them.", setup_friends),
    ("lcs", "seqs.fasta has 40 DNA sequences. Compute the length of the longest common subsequence for every pair and "
            "show the 5 most similar pairs.", setup_seqs),
    ("spell", "For every word in typos.txt, suggest the closest words from dictionary.txt by edit distance (up to 3 "
              "suggestions at the smallest distance). Write them to suggestions.txt and tell me how many typos had "
              "an exact one-edit fix.", setup_typos),
    ("poker", "Each line of poker.txt has ten cards: the first five are player 1's hand and the last five are "
              "player 2's. How many hands does player 1 win under standard poker rules?", setup_hands),
    # games
    ("tictactoe", "Work out tic-tac-toe completely: how many distinct legal positions are reachable, how many games "
                  "end in a win for X, for O, and in a draw, and what is the best opening move?", setup_none),
    ("blackjack", "Simulate 1 million hands of blackjack (fixed seed, 6-deck shoe reshuffled at 75%) with a simple "
                  "strategy: hit below 17, stand on 17+, dealer stands on soft 17. What's the player's expected "
                  "return per hand?", setup_none),
    ("connect4", "Make two simple Connect Four bots, one random and one that looks 2 moves ahead (wins if it can, "
                 "blocks if it must), play 2000 games between them with a fixed seed alternating who starts, and "
                 "report the win rates.", setup_none),
    # CLI tools
    ("todo", "Make me a command-line todo app: add a task with a priority and an optional due date, list them "
             "sorted by priority then due date, mark done, and delete. Store it in a local file. Demo it with a "
             "few tasks.", setup_none),
    ("wc", "Write a tool like wc that prints lines, words and characters (counting characters, not bytes) for each "
           "file in ./texts plus a total, aligned in columns.", setup_texts),
    ("du", "Show me what's taking space in ./project: the size of each directory including subdirectories, sorted "
           "largest first with human-readable sizes, and the 10 largest files.", setup_project),
    # algorithms
    ("median", "stream.txt has 200,000 numbers. Print the running median after every 20,000 numbers, processing them "
               "one at a time as if they were arriving live.", setup_stream),
    ("huffman", "Compress book.txt with Huffman coding: show the compressed size versus the original, the 10 most "
                "frequent symbols with their codes, and prove decoding gives back the original exactly.", setup_book),
    ("matmul", "Multiply the two 250x250 integer matrices in matrix_a.txt and matrix_b.txt and print the trace and "
               "the sum of all entries of the result.", setup_matrix),
    ("sorts", "Implement merge sort, quicksort and heapsort, check each against the built-in sort on the 200,000 "
              "numbers in nums.txt, and show how long each took.", setup_nums),
    ("ratelimit", "requests.log is a request log (timestamp in seconds, client IP, request). Replay it through a "
                  "token-bucket rate limiter of 10 requests per second with bursts of 20, per client, and report how "
                  "many requests each of the top 5 clients would have had rejected.", setup_ratelimit),
    ("stairs", "How many different ways are there to climb a staircase of 1000 steps if you can take 1, 2 or 3 "
               "steps at a time? Give me the exact number and how many digits it has.", setup_none),
]
