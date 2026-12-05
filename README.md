# policy-book

Offline personal insurance policy register. Write down each policy you hold,
then record in your own words what it covers, what it excludes, its limits
and its claim steps, with the page or clause you read it from. The book then
answers: which premiums fall due soon, which waiting periods are still
running, and which policies you have not yet written the exclusions or claim
steps for. The answer to "mera policy kya cover karti hai, aur kab renew
karni hai" without hunting through a PDF.

Zero dependencies. Python 3.9+. Single file. Data lives in one JSON store
written with atomic replace.

## The itch

Razorpay's [Fix My Itch](https://razorpay.com/m/fix-my-itch/) initiative
lists (FinTech category, itch score 82, verified on the live page on
2026-12-05):

> Why don't people understand the insurance policies they buy?

That list is AI-curated from crowdsourced problems; inclusion is not proof
of market demand. This repo is one small take on one entry. It does not
explain policies or read policy documents. It gives you one place to write
down what you found when you read yours, so the gaps in what you know are
visible.

## What exists already

A dated look at the landscape (2026-12-05): insurance policy trackers with
renewal reminders are a common product. A web search that day surfaced
TrackMyNetWorth, My Insurance Alert, TrackEase, PolicyTracker, PolicyDay,
CoverSure, Coverfox and several policy-wallet apps. This repo makes no
uniqueness claim. It differs only in scope: free, offline, one file, no
account, no document upload, and the coverage notes are whatever you type.

## Install

Python 3.9 or newer. No dependencies, nothing to install:

```
curl -O https://raw.githubusercontent.com/mehul82099/policy-book/main/policy_book.py
python3 policy_book.py --help
```

## A run

```
$ python3 policy_book.py init
created policy-book store: policy-book.json
$ python3 policy_book.py add "Family Health" --kind health --insurer Acme --number H-1 --sum-insured 500000 --premium 12,500 --due 2026-12-20 --waiting-until 2027-01-15
added policy #1: Family Health (health)
$ python3 policy_book.py add "Bike Cover" --kind motor --insurer Zed --sum-insured 60000 --premium 1850.50 --due 2026-12-01
added policy #2: Bike Cover (motor)
$ python3 policy_book.py fact 1 excluded "pre-existing disease for first 3 years" --ref "p.12 cl 4.1"
noted under #1: excluded
$ python3 policy_book.py fact 1 claim-step "tell the insurer within 48 hours of admission"
noted under #1: claim-step
$ python3 policy_book.py list
#1 Family Health (health, Acme) sum insured 500000.00 premium 12500.00 due 2026-12-20
#2 Bike Cover (motor, Zed) sum insured 60000.00 premium 1850.50 due 2026-12-01
$ python3 policy_book.py due --as-of 2026-12-05 --days 30
premiums due by 2026-12-05 + 30 day(s):
#2 Bike Cover           Rs    1850.50  2026-12-01  (OVERDUE by 4 day(s))
#1 Family Health        Rs   12500.00  2026-12-20  (in 15 day(s))
$ python3 policy_book.py waiting --as-of 2026-12-05
waiting periods still running on 2026-12-05:
#1 Family Health        ends 2027-01-15 (41 day(s) left)
$ python3 policy_book.py gaps
policies with gaps in what you have written down:
#2 Bike Cover           missing: excluded, claim-step
$ python3 policy_book.py show 1
#1 Family Health
kind: health  insurer: Acme  number: H-1
sum insured: Rs 500000.00  premium: Rs 12500.00  next due: 2026-12-20
waiting period until: 2027-01-15
covered:
  (nothing written down yet)
excluded:
  - pre-existing disease for first 3 years  [p.12 cl 4.1]
limit:
  (nothing written down yet)
claim-step:
  - tell the insurer within 48 hours of admission
$ python3 policy_book.py paid 2 --on 2026-12-05 --next-due 2027-12-01
recorded premium for #2, next due 2027-12-01
$ python3 policy_book.py due --as-of 2026-12-05 --days 30
premiums due by 2026-12-05 + 30 day(s):
#1 Family Health        Rs   12500.00  2026-12-20  (in 15 day(s))
```

Every date is given explicitly (`--as-of`, `--due`); the tool never reads
"today". The example policies, insurers and amounts are made up.

## Commands

- `init` - create the store (refuses to overwrite an existing one)
- `add NAME --kind K --insurer I --sum-insured R --premium R --due DATE
  [--number N] [--waiting-until DATE]` - add a policy
- `fact ID covered|excluded|limit|claim-step TEXT [--ref WHERE]` - write down
  something the policy says, in your own words
- `paid ID --on DATE --next-due DATE [--amount R]` - record a premium and
  move the due date
- `list` / `show ID` - policies, or one policy with its notes
- `due --as-of DATE [--days 30]` - premiums due soon or overdue
- `waiting --as-of DATE` - waiting periods still running
- `gaps` - policies with no exclusions or no claim steps written down

## Limits

- It stores what you type. It does not read policy documents, check that
  your notes are right, or tell you whether a policy suits you. It is not
  insurance advice.
- The `gaps` command only checks that notes of a kind exist, not that they
  are complete or correct.
- No reminders or notifications; you run `due` when you want to know.
- Amounts are rupee figures stored as integer paise; there is no currency or
  tax handling.
- Durability is limited to the tested atomic-replace write of the JSON store;
  keep your own backups.

## Tests

```
python3 -m unittest -v
```

Runs on ubuntu-24.04 and windows-latest against Python 3.9 and 3.13 in CI.

## License

MIT, see [LICENSE](LICENSE).
