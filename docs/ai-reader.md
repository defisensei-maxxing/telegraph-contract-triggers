# How the contract Miner uses a language model

Miner #6893 answers with written rules first. When the rules say they could not read a question, and only then,
the question goes to `gemini-3.5-flash-lite` on Google Cloud.

1. The model picks the kind of question and copies the words that fill each role, such as the rate or the due date.
   It is told not to answer or calculate.
2. `miner/reader.py` checks that every copied piece is in the question, and that no sum or date was passed over.
3. Code reads the figures out of those words and works out the answer. The model never supplies a figure, a date or a verdict.
4. If the model fails, takes more than 4 seconds, or copies something that is not in the question, the rules' answer stands.

An answer reached this way carries `"read_by": "language model, checked and worked out in code"`.

## What we measured, 28 December 2026

30 new everyday contract questions, written by us and not used to tune either version before the run:

| | Right | Unclear | Wrong |
|---|---|---|---|
| Rules alone | 7 | 19 | 4 |
| Rules, then the reader | 20 | 6 | 4 |

The reader supplied 13 of those answers and all 13 were right. The 4 wrong ones came from the rules; the rules now return
`Unclear` for those kinds of question, and that change has not been measured on new questions.
Each call took 0.6 to 1.0 seconds and cost about USD 0.0006 at list price. This is our own test, not outside demand.

## Running it

Off by default. Set `READER_KEY` (a Google Cloud key limited to `aiplatform.googleapis.com`) and `READER_URL`
(`https://aiplatform.googleapis.com/v1/projects/<project>/locations/global/publishers/google/models`).
`READER_DAILY_USD` caps the spending per day (default 1); after that the rules answer alone. After three faults in a row the
service rests for a minute. Tests: `python3 miner/test_reader.py`, which calls no model.
