# What happens to your data

**Client data is never used to train models or build Trellis packs.**

## What is stored, and for how long

| What | Where | Kept |
|---|---|---|
| Your system's address and settings | Trellis' database on this computer | until you delete it |
| Your system's key | this computer's keychain, never the database | until you replace it or delete the system |
| Your test cases and their versions | the database | until you delete them |
| Answers, conversations, agent traces, reasons for a score | the database | 30 days, or the number you choose (1 to 365) |
| Reports you export | the database | the same as answers |
| Scores: passed, failed or skipped for each case | the database | until you delete them, so you can compare over time |
| Audit log: who did what, and when | the database | until you delete all data |

The database is `~/.trellis/app/client.sqlite`. Only this computer's user account can open it. It is not
encrypted by Trellis, so turn on FileVault. Backups of this computer, such as Time Machine, may hold
older copies, and Trellis can't delete those.

## Who can see it

- **You**, after signing in, and scripts that hold an API token you made.
- **Anyone who can use this computer's user account.**
- **Nobody over the network.** Trellis accepts connections only from this computer.

## What leaves this computer

| Sent | To | When |
|---|---|---|
| Test questions | your own system | in every run |
| Questions, expected answers and your system's answers | a judge model at an outside company | only if you allow outside models **and** switch the judge on |
| Questions | hosted models at outside companies | only if you allow outside models **and** choose them for a run |

**Outside models are off until you allow them.** Trellis uses free services, and their terms may let them
keep what they are sent or use it to improve their models. Trellis can't prevent that. Leave the setting
off if your cases or answers are confidential: every check except the judge still works.

Client data is never sent to the database that holds Trellis' own test cases.

## Keys

- A key goes in once and is never shown again. You can only replace it.
- Keys and tokens that appear in a stored reply are replaced before saving. This works by recognising
  your key and common key formats, so an unusual secret in an answer could be missed.
- Trellis doesn't write keys to logs or reports.

## What you control

- **How long** answers and traces are kept.
- **Traces:** whether to store them at all, for each system. Without storage they are still graded.
- **Outside models:** allowed or not.
- **Delete all data:** removes systems, keys, cases, versions, runs, answers, reports and the audit log,
  and overwrites the space they used. Your account, settings and API tokens stay, and so does one log
  entry with the number of items deleted. An automatic test checks that nothing is left in the file.

## Testing a live system

A test sends real requests. An agent that can act may really send an email or issue a refund. Use a test
copy. Trellis warns you before a run on a production system, and sends an agent each question only once.

## Planned

- **A worker inside your own network,** so questions, answers and keys never leave it.
- **Storage in India** (Mumbai) for the hosted version.
