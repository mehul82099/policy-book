#!/usr/bin/env python3
"""policy-book: offline personal insurance policy register.

Write down each policy you hold, then record in your own words what it
covers, what it excludes, its limits and the claim steps, with the page or
clause you read it from. The book answers: which premiums fall due soon,
which waiting periods are still running, and which policies you have not yet
written the exclusions or claim steps for.

It does not read policy documents and it gives no insurance advice. It only
keeps what you write down.

Zero dependencies. Python 3.9+. Single file. Data lives in one JSON store
written with atomic replace (temp file + os.replace).
"""

import argparse
import datetime
import json
import os
import re
import sys
import tempfile

STORE_VERSION = 1
FACT_KINDS = ("covered", "excluded", "limit", "claim-step")
RE_AMOUNT = re.compile(r"^\d+(\.\d{1,2})?$")


class StoreError(Exception):
    pass


def parse_date(text):
    try:
        return datetime.date.fromisoformat(text)
    except (ValueError, TypeError):
        raise argparse.ArgumentTypeError(
            "date must be YYYY-MM-DD (got %r)" % text)


def parse_amount_paise(text):
    t = text.strip().replace(",", "")
    if not RE_AMOUNT.match(t):
        raise argparse.ArgumentTypeError("bad amount: %r" % text)
    if "." in t:
        rupees, paise = t.split(".", 1)
        paise = (paise + "00")[:2]
    else:
        rupees, paise = t, "00"
    return int(rupees) * 100 + int(paise)


def fmt_paise(p):
    return "%d.%02d" % (p // 100, p % 100)


def empty_store():
    return {"version": STORE_VERSION, "policies": []}


def load_store(path):
    if not os.path.exists(path):
        raise StoreError(
            "no policy-book store at %s (run: policy_book.py init --store %s)"
            % (path, path))
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise StoreError("cannot read store %s: %s" % (path, exc))
    if data.get("version") != STORE_VERSION:
        raise StoreError("unsupported store version in %s" % path)
    return data


def save_store(path, data):
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".policy-book-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def find_policy(data, pid):
    for p in data["policies"]:
        if p["id"] == pid:
            return p
    raise StoreError("no policy with id %d" % pid)


def cmd_init(args):
    if os.path.exists(args.store):
        print("store already exists: %s" % args.store)
        return 1
    save_store(args.store, empty_store())
    print("created policy-book store: %s" % args.store)
    return 0


def cmd_add(args):
    data = load_store(args.store)
    pid = max([p["id"] for p in data["policies"]] or [0]) + 1
    data["policies"].append({
        "id": pid,
        "name": args.name,
        "kind": args.kind,
        "insurer": args.insurer,
        "number": args.number,
        "sum_insured_paise": args.sum_insured,
        "premium_paise": args.premium,
        "due": args.due.isoformat(),
        "waiting_until": args.waiting_until.isoformat()
        if args.waiting_until else None,
        "facts": [],
        "payments": [],
    })
    save_store(args.store, data)
    print("added policy #%d: %s (%s)" % (pid, args.name, args.kind))
    return 0


def cmd_fact(args):
    data = load_store(args.store)
    p = find_policy(data, args.id)
    p["facts"].append({"kind": args.fact_kind, "text": args.text,
                       "ref": args.ref})
    save_store(args.store, data)
    print("noted under #%d: %s" % (args.id, args.fact_kind))
    return 0


def cmd_paid(args):
    data = load_store(args.store)
    p = find_policy(data, args.id)
    p["payments"].append({"on": args.on.isoformat(),
                          "amount_paise": args.amount
                          if args.amount is not None else p["premium_paise"]})
    p["due"] = args.next_due.isoformat()
    save_store(args.store, data)
    print("recorded premium for #%d, next due %s"
          % (args.id, args.next_due.isoformat()))
    return 0


def cmd_list(args):
    data = load_store(args.store)
    if not data["policies"]:
        print("no policies yet")
        return 0
    for p in data["policies"]:
        print("#%d %s (%s, %s) sum insured %s premium %s due %s"
              % (p["id"], p["name"], p["kind"], p["insurer"],
                 fmt_paise(p["sum_insured_paise"]),
                 fmt_paise(p["premium_paise"]), p["due"]))
    return 0


def cmd_show(args):
    data = load_store(args.store)
    p = find_policy(data, args.id)
    print("#%d %s" % (p["id"], p["name"]))
    print("kind: %s  insurer: %s  number: %s"
          % (p["kind"], p["insurer"], p["number"]))
    print("sum insured: Rs %s  premium: Rs %s  next due: %s"
          % (fmt_paise(p["sum_insured_paise"]),
             fmt_paise(p["premium_paise"]), p["due"]))
    if p["waiting_until"]:
        print("waiting period until: %s" % p["waiting_until"])
    for kind in FACT_KINDS:
        items = [f for f in p["facts"] if f["kind"] == kind]
        print("%s:" % kind)
        if not items:
            print("  (nothing written down yet)")
        for f in items:
            ref = "  [%s]" % f["ref"] if f["ref"] else ""
            print("  - %s%s" % (f["text"], ref))
    return 0


def cmd_due(args):
    data = load_store(args.store)
    rows = []
    for p in data["policies"]:
        due = datetime.date.fromisoformat(p["due"])
        delta = (due - args.as_of).days
        if delta <= args.days:
            rows.append((delta, p))
    if not rows:
        print("nothing due within %d day(s) of %s"
              % (args.days, args.as_of.isoformat()))
        return 0
    print("premiums due by %s + %d day(s):"
          % (args.as_of.isoformat(), args.days))
    for delta, p in sorted(rows, key=lambda r: (r[0], r[1]["id"])):
        if delta < 0:
            when = "OVERDUE by %d day(s)" % (-delta)
        elif delta == 0:
            when = "due today"
        else:
            when = "in %d day(s)" % delta
        print("#%d %-20s Rs %10s  %s  (%s)"
              % (p["id"], p["name"], fmt_paise(p["premium_paise"]),
                 p["due"], when))
    return 0


def cmd_waiting(args):
    data = load_store(args.store)
    rows = []
    for p in data["policies"]:
        if p["waiting_until"]:
            end = datetime.date.fromisoformat(p["waiting_until"])
            left = (end - args.as_of).days
            if left > 0:
                rows.append((left, p))
    if not rows:
        print("no waiting periods running on %s" % args.as_of.isoformat())
        return 0
    print("waiting periods still running on %s:" % args.as_of.isoformat())
    for left, p in sorted(rows, key=lambda r: (r[0], r[1]["id"])):
        print("#%d %-20s ends %s (%d day(s) left)"
              % (p["id"], p["name"], p["waiting_until"], left))
    return 0


def cmd_gaps(args):
    data = load_store(args.store)
    needed = ("excluded", "claim-step")
    out = []
    for p in data["policies"]:
        have = {f["kind"] for f in p["facts"]}
        missing = [k for k in needed if k not in have]
        if missing:
            out.append((p, missing))
    if not out:
        print("every policy has exclusions and claim steps written down")
        return 0
    print("policies with gaps in what you have written down:")
    for p, missing in out:
        print("#%d %-20s missing: %s" % (p["id"], p["name"],
                                         ", ".join(missing)))
    return 0


def build_parser():
    p = argparse.ArgumentParser(
        prog="policy_book.py",
        description="Offline insurance policy register: what you hold, "
                    "what you wrote down about it, what falls due.")
    p.add_argument("--store", default="policy-book.json",
                   help="path to the JSON store (default: policy-book.json)")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("init", help="create a new empty store")
    sp.set_defaults(func=cmd_init)

    sp = sub.add_parser("add", help="add a policy")
    sp.add_argument("name")
    sp.add_argument("--kind", required=True,
                    help="e.g. health, term-life, motor, home, travel")
    sp.add_argument("--insurer", required=True)
    sp.add_argument("--number", default="")
    sp.add_argument("--sum-insured", type=parse_amount_paise, required=True,
                    help="rupees, e.g. 500000")
    sp.add_argument("--premium", type=parse_amount_paise, required=True,
                    help="rupees per payment")
    sp.add_argument("--due", type=parse_date, required=True,
                    help="next premium due date, YYYY-MM-DD")
    sp.add_argument("--waiting-until", type=parse_date, default=None,
                    help="end of the initial waiting period, YYYY-MM-DD")
    sp.set_defaults(func=cmd_add)

    sp = sub.add_parser("fact", help="write down something the policy says")
    sp.add_argument("id", type=int)
    sp.add_argument("fact_kind", choices=FACT_KINDS)
    sp.add_argument("text")
    sp.add_argument("--ref", default="",
                    help="page or clause you read it from")
    sp.set_defaults(func=cmd_fact)

    sp = sub.add_parser("paid", help="record a premium payment")
    sp.add_argument("id", type=int)
    sp.add_argument("--on", type=parse_date, required=True)
    sp.add_argument("--next-due", type=parse_date, required=True)
    sp.add_argument("--amount", type=parse_amount_paise, default=None)
    sp.set_defaults(func=cmd_paid)

    sp = sub.add_parser("list", help="list policies")
    sp.set_defaults(func=cmd_list)

    sp = sub.add_parser("show", help="show one policy and its notes")
    sp.add_argument("id", type=int)
    sp.set_defaults(func=cmd_show)

    sp = sub.add_parser("due", help="premiums due soon or overdue")
    sp.add_argument("--as-of", type=parse_date, required=True)
    sp.add_argument("--days", type=int, default=30)
    sp.set_defaults(func=cmd_due)

    sp = sub.add_parser("waiting", help="waiting periods still running")
    sp.add_argument("--as-of", type=parse_date, required=True)
    sp.set_defaults(func=cmd_waiting)

    sp = sub.add_parser("gaps", help="policies missing exclusions or "
                        "claim steps")
    sp.set_defaults(func=cmd_gaps)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except StoreError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
