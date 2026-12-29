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
| Not checked | no | nothing could decide, for example because the case needs an AI grader and none was used |

A missed **optional** point is reported and never fails a case.

## Comparing two releases

A comparison uses only cases that both runs asked and answered. It lists what was fixed and what broke, and
says whether chance could explain the difference. "This could be chance" doesn't mean the releases are
equal. It means there are too few changed cases to tell.

## The AI grader

An AI grader judges meaning, which code can't. It makes mistakes. Read its reason before you act on a single
case, and trust a pattern over one verdict.
