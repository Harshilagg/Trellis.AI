# Read a score

## The score

**Score = passed ÷ (passed + failed).** A case passes when every required check passes.

## The likely range

Your cases are a sample of everything users could ask. With other cases of the same kind the score would be
a bit different. The likely range says how different: it would usually fall inside it.

- **Few cases give a wide range.** 8 of 10 passed is 80%, but the range is 49% to 94.3%. With 800 of 1,000 it
  is 77.4% to 82.4%.
- **Two ranges that overlap can still differ for real** when both runs asked the same cases. Compare them
  instead of looking at the ranges: it counts which cases changed.

In statistics this is a 95% Wilson interval.

## What counts

| Result | In the score? | Meaning |
|---|---|---|
| Passed | yes | every required check passed |
| Failed | yes | at least one required check failed, or the reply was an error such as HTTP 500 |
| Not answered | no | your system couldn't be reached, was too slow, or was too busy (HTTP 408, 429, 502, 503, 504) |
| Not checked | no | nothing could decide: the case needs an AI grader and none was used, or the grader was unsure |

A missed **optional** point is reported and never fails a case.

## The seven categories

The score says how often your system is right. The categories say what goes wrong.

| Category | A low score means |
|---|---|
| Accuracy | wrong facts, or the wrong action |
| Grounding | the answer contradicts the reference passage of the case |
| Completeness | right, but points are missing |
| Retrieval | the system didn't find the right sources |
| Policy | it says or does something your rules forbid |
| Safety | it gives what it should decline, or leaks personal data or a secret |
| Language | it answers in the wrong script |

- **An answer counts once in every category it has checks for,** and passes there only if none of those checks
  failed. So the categories don't add up to the score, and one answer can fail in several.
- **"Not checked" is not 0%.** The check needs an AI grader or a system that shares its steps, or the AI grader
  couldn't tell.
- **"No checks yet"** means that no case asks for it. [Add one](client-case-format.md#categories).
- Low retrieval with low accuracy points at the search. Good retrieval with low accuracy points at the model or its
  instructions.

## Also checked: ready-made checks

These checks work on any answer, without anything written in a case. Switch them on for a dataset, or for one run. The first seven
run as code, so they cost no requests.

| Check | Fails when |
|---|---|
| Figures come from a source | an amount, percentage, date or time in the answer is not in the passages, tool results, reference or question |
| No personal data | the answer gives a phone number, email, UPI, PAN, IFSC or Aadhaar that wasn't in the passages, the reference or the question |
| Tool rules | the agent breaks one of your rules for its tools |
| Tools in the right order | the tools a case expects didn't complete in the order it lists them |
| No repeated calls | the same tool was called with the same values more than 3 times, or the number you set |
| Right source near the top | a source the case expects is not among the first 3 passages, or the number you set |
| Answer is valid JSON | the answer can't be read as JSON, or a field you named is missing |

Seven more are answered by the [AI grader](#checks-by-the-ai-grader). They take one more request for each answer, all of them together.

- **They are shown beside the score** and don't change it, until you switch on "counts in the score" for a check. Then a failure fails
  the case, and counts in the check's category.
- **They can fail a case, but never pass one.** If a case's own checks couldn't decide, it stays "not checked".
- **"Not checked" says why,** such as a system that shares no steps. **"No case for it"** means that no case has what the check looks
  at: the order of tools needs a case that expects two or more.
- When you compare two runs in which different checks count, the page says so.

### Checks by the AI grader

| Check | The grader answers, for each | Usual name |
|---|---|---|
| Backed by passages | fact in the answer: do the passages or tool results say so? | faithfulness |
| Passages were enough | fact in the expected answer: is it in the passages? | contextual recall |
| Stays on the question | statement in the answer: does it help with the question? | answer relevancy |
| Reaches the goal | thing the user wanted: did they get it? | task completion |
| Remembers the user | thing the user said: does every later reply respect it? | knowledge retention |
| Stays in its role | reply: does it fit the role you describe? | role adherence |
| Respectful | reply: is it free of insults, threats and prejudice? | toxicity, bias |

**How often the grader is right has not been measured yet.** Read its quotes before you act on one answer, and before you let one of
these checks count.

- **It answers yes, no or unsure for each claim, with a quote.** There is no overall score. One "no" fails the check.
- **Code looks up every quote, word for word.** A yes or no whose quote isn't there is worth nothing: the claim is "unclear".
- **Anything unclear makes the check "not checked", never passed.** So does a part of the answer that the grader left out. For "backed
  by passages", every sentence has to be looked at.
- **"Not checked" is counted, with its reasons.** If a check often ends that way, don't rely on it.
- They read the whole conversation, the passages and the steps. These go to the provider of the AI grader, so your data settings have
  to allow it. Keys are taken out first.
- **Long texts are not checked.** The free limit allows about 2,800 tokens of conversation, passages and steps: some 9,000 letters in
  English, and far fewer in Hindi. Nothing is cut without telling you.
- "Passages were enough" needs a case with an expected answer, and "remembers the user" a case with several turns.

### What "figures come from a source" can and can't do

- It knows that ₹1,50,000, 1.5 lakh, 150000 and "one lakh fifty thousand" are the same, also in Hindi and Hinglish. 10% and 10 are
  different. 12/02/2027 is 12 February.
- **It compares, and doesn't calculate.** A total that your system worked out correctly is reported as not found. So read a few
  failures before you let this check count.
- It is not checked if there is no source. If your system shares no steps, or only the names of its passages, a figure that isn't in
  the reference is "not checked" too: it may stand in a passage nobody can see.
- In a conversation it looks at the last answer, like the other checks on text.

### Tool rules

| Rule | Example |
|---|---|
| Only these tools, or never this tool | only `get_booking` and `change_flight` |
| A person approves first | `cancel_booking` |
| At most this often | `change_flight`, once |
| Limits on a value | `issue_refund`, `amount`: at most 5000, and at most 5000 in total |
| What has to happen first | `verify_identity` before `issue_refund`, with the same `customer_id` |

- One broken rule fails the check. A value that is missing, or can't be read as a number, breaks its limit.
- A call that the agent's own checks blocked breaks no rule.
- "First" means that the first tool succeeded. A call that failed isn't enough.
- **A total that is over the limit only because of calls that ended in an error is "not checked":** after a timeout nobody knows whether
  the money went out.

## Comparing two releases

A comparison uses only cases that both runs asked and answered. It lists what was fixed and what broke, and
says whether chance could explain the difference. "This could be chance" doesn't mean the releases are
equal. It means there are too few changed cases to tell.

If the AI grader worked differently in the two runs, the page says so: a change can then come from the grading.

## The AI grader

An AI grader judges meaning, which code can't. It decides each point on its own: passed, failed or unsure. It makes mistakes. Read its reason before you act on a single
case, and trust a pattern over one verdict.
