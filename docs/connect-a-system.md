# Connect a system

Your system is tested over HTTP, through the same address your own app uses. It needs no access to
your code.

## The two formats

**OpenAI-compatible.** Choose this if your system answers at an address ending in `/chat/completions`. Give
the address and the model name. Nothing else is needed.

**Custom JSON.** Choose this for any other API. Write the request as your system expects it, and put
`{question}` where the question goes:

```json
{"message": "{question}", "session": "{session_id}"}
```

| Slot | Filled with |
|---|---|
| `{question}` | the question; always needed |
| `{session_id}` | the same value in every turn of one conversation |
| `{history}` | the earlier turns, as a list of messages |
| `{system_prompt}`, `{context}` | the texts you save with the system |

A case with several turns needs `{session_id}` or `{history}`. Without one, your system couldn't know what
was said before.

## Where the answer is

The test sends one short greeting and looks for the answer in the reply. If exactly one text has a usual name,
such as `reply` or `answer`, it is used. Otherwise you choose from the texts that were found.

You can also write the location yourself: `$.data.reply`, or `$.choices[0].text` for the first entry of a
list.

## Keys

The key goes into your computer's keychain and is never shown again; you can only replace it. By default it
is sent as `Authorization: Bearer <key>`. Under Advanced you can change the header name, such as
`X-API-Key`.

## Limits and safety

- **Daily limit.** Your system never gets more requests in 24 hours than you allow. Tests of the connection and
  the playground count too.
- **Use a test copy if you can.** A test sends real requests. An agent that can act may really send an email
  or issue a refund.
- **Agents get each question once.** Other systems get one more try after an error.
- **Five failures in a row stop a run,** so a system that is down isn't flooded.

## When the test fails

| Message | What to do |
|---|---|
| Can't reach this address | Check the address, and that the system is running |
| The key was refused | Enter the key again, and check the header name under Advanced |
| Nothing is at this address (HTTP 404) | The server is right but the path is wrong |
| The system did not accept the request | Compare your request with what your API expects |
| Choose where the answer is | Pick the right text from the list |
| No reply within 60 seconds | Raise the wait limit under Advanced |
