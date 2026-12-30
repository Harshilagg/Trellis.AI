# What happens to your data

**Client data is never used to train models or build other datasets.**

## What is stored, and for how long

| What | Where | Kept |
|---|---|---|
| Your system's address and settings | a database on this computer | until you delete it |
| Your system's key | this computer's keychain, never the database. With Docker, an encrypted file | until you replace it or delete the system |
| Questions you try in the playground, and the answers | nowhere: they are shown once. The log records only that you asked | not kept |
| Your test cases and their versions | the database | until you delete them |
| Answers, conversations, agent traces, reasons for a score | the database | 30 days, or the number you choose (1 to 365) |
| Reports you export | the database | the same as answers |
| Scores: passed, failed or skipped for each case | the database | until you delete them, so you can compare over time |
| Audit log: who did what, and when | the database | until you delete all data |

The database is `~/.trellis/app/client.sqlite`. Only this computer's user account can open it. It is not
encrypted by itself, so turn on FileVault. Backups of this computer, such as Time Machine, may hold
older copies, and they can't be deleted from here.

## Who can see it

- **Anyone who can use this computer,** because there is no sign-in. Lock it when you leave.
- **Scripts** that hold an API token you made.
- **Nobody over the network,** unless you start the app on another address. That works only with an access
  password, and then everyone who knows the password sees everything. Put HTTPS in front of it.

## What leaves this computer

| Sent | To | When |
|---|---|---|
| Test questions | your own system | in every run, connection test and playground question |
| Questions, expected answers and your system's answers | the AI grader (a judge model), at a provider you allowed | only if you allow outside processing **and** switch the grader on |
| Questions, and any prompt or context you add | hosted models, at a provider you allowed | only if you allow outside processing **and** choose them for a run |

## Outside providers

**"Allow outside model processing" is off until you switch it on,** and then it covers only the providers you
name. A provider can be named only if its terms say it doesn't train on data sent through its API.

| Provider | Can be allowed? | Why |
|---|---|---|
| Groq | **Yes** | Its [Services Agreement](https://console.groq.com/docs/legal/services-agreement), section 4.2: "Groq is not permitted to use Inputs or Outputs for training or fine-tuning any AI Model Services or other models" unless the customer asks for it. Last changed 22 June 2026, read 29 December 2026. |
| Google Gemini, free tier | **Never** | Free use may be used to improve Google's products |
| OpenRouter, free models | **Never** | The companies behind free models may log and train on what they are sent |

About Groq, from its [data page](https://console.groq.com/docs/your-data):

- It doesn't keep questions and answers by default. It may log some for up to 30 days to fix faults or look
  into abuse. The account owner can switch that off with "Zero Data Retention" in Groq's data controls.
- What it does keep is stored in the **United States**.

The rule is checked when a run starts, again by the program that does the run, and again when you change the
setting. If you withdraw a provider, open runs that need it are cancelled; a request already on its way can
still arrive. The audit log shows every change to this setting and, for each run, which providers were sent
your data.

With the setting off, every check except the AI grader still works.

Client data is never sent to the database that holds the makers' own test cases.

## Keys

- A key goes in once and is never shown again. You can only replace it.
- Keys and tokens that appear in a stored reply are replaced before saving. This works by recognising
  your key and common key formats, so an unusual secret in an answer could be missed.
- Keys and the access password are never written to logs or reports.

## What you control

- **How long** answers and traces are kept.
- **Traces:** whether to store them at all, for each system. Without storage they are still graded.
- **Outside model processing:** off, or on for the providers you name.
- **Delete all data:** removes systems, keys, cases, versions, runs, answers, reports and the audit log,
  and overwrites the space they used. Your settings and API tokens stay, and so does one log
  entry with the number of items deleted. An automatic test checks that nothing is left in the file.

## Testing a live system

A test sends real requests. An agent that can act may really send an email or issue a refund. Use a test
copy. You are warned before a run on a production system, and an agent gets each question only once. A reset address is
called only if you set one, and only before a run.

## Planned

- **A worker inside your own network,** so questions, answers and keys never leave it.
- **Storage in India** (Mumbai) for the hosted version.
