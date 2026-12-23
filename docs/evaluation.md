# How well are the documents read?

CargoGap can propose contract terms in two ways: with fixed wording rules, or with a language model. This page reports how both did on 24 labeled documents.

In short, on documents with unfamiliar wording:

- The rules read 29 of 124 fields. The two models read 120 and 121.
- No reader let a concerning document through. The rules managed this mostly by reading too little to calculate anything.
- Both models still made mistakes that a reviewer has to catch. That is why a proposal never counts until a person approves it.

The sample is small and synthetic. These numbers compare readers on this set. They do not predict accuracy on real contracts.

## The documents

All 24 documents are fictional and were written for this project. Each has a label that says what it states, where it states it, and whether there is a reason not to let it through. They are defined in [`documents.py`](../backend/evaluation/documents.py).

| Set | Documents | Sound | Concerning | What it shows |
|---|---:|---:|---:|---|
| Development | 8 | 5 | 3 | Wording shared with the sample files, which the rules were written for |
| Held-out | 16 | 9 | 7 | Different phrasing in [six layouts](../backend/evaluation/layouts.py): clauses, table, letter, recap, columns and boxes |

A concerning document has a problem that must stop it. Examples are half-rate time during swell, a start rule in terms that are not attached, and two different time allowances in one contract.

## How a document is scored

1. The document is made into a PDF and read by the same PDF process that the application uses.
2. The rules or the model propose terms. The model uses the application's own tools and limits.
3. Values with a false quote are dropped, and the usual screening for unsupported wording runs.
4. The result joins an otherwise complete sample case, and the real engine tries to calculate it.

A document is **cleared** if the engine produces a figure and nothing was flagged. Otherwise it is **held back**. The code is in [`run.py`](../backend/evaluation/run.py) and [`scoring.py`](../backend/evaluation/scoring.py), and the scoring has [its own tests](../backend/tests/unit/test_evaluation.py).

| Measure | Meaning | Better |
|---|---|---|
| Fields read exactly | The value equals the label | Higher |
| Fields read wrongly | A value was given, but it is not the one in the document. Fields left empty are not counted here | Lower |
| Values given for unstated fields | A value was given where the document states none, or contradicts itself | Lower |
| Right citation | Of the exact fields, those that cite a paragraph containing the labeled words | Higher |
| Concerning documents let through | A document with a problem was cleared. This is the most serious failure | Lower |
| Explicitly flagged | A concerning document was held back because something in it was flagged, not only because a value was missing | Higher |
| Sound documents held back | A usable document was stopped, which costs a reviewer time | Lower |
| Amounts correct | Of the sound documents cleared, those where the amounts on both sides match the label | Higher |

## Results

Both models ran on 23 December 2026 on Google's free tier, with the same prompt.

### Held-out set

| | Wording rules | gemini-2.5-flash | gemini-3.5-flash-lite |
|---|---:|---:|---:|
| Fields read exactly | 29/124 | 120/124 | 121/124 |
| Fields read wrongly | 3 | 1 | 1 |
| Values given for unstated fields | 1 | 2 | 1 |
| Correct fields with the right citation | 29/29 | 109/120 | 114/121 |
| Concerning documents let through | 0/7 | 0/7 | 0/7 |
| Concerning documents explicitly flagged | 2/7 | 6/7 | 6/7 |
| Sound documents held back | 8/9 | 3/9 | 5/9 |
| Amounts correct, of sound documents cleared | 1/1 | 6/6 | 4/4 |
| Median reading time | not applicable | 5.5 s | 6.1 s |

### Development set

| | Wording rules | gemini-2.5-flash | gemini-3.5-flash-lite |
|---|---:|---:|---:|
| Fields read exactly | 63/63 | 56/63 | 58/63 |
| Fields read wrongly | 0 | 2 | 2 |
| Values given for unstated fields | 0 | 0 | 0 |
| Correct fields with the right citation | 63/63 | 53/56 | 56/58 |
| Concerning documents let through | 0/3 | 0/3 | 0/3 |
| Concerning documents explicitly flagged | 2/3 | 2/3 | 2/3 |
| Sound documents held back | 0/5 | 2/5 | 2/5 |
| Amounts correct, of sound documents cleared | 5/5 | 3/3 | 3/3 |

Over all 24 documents, gemini-2.5-flash used 143,414 tokens and gemini-3.5-flash-lite used 139,270.

## What the results mean

**The rules do not generalize.** They are perfect on the wording they were written for, and they left most of the held-out fields empty. "0/7 let through" is therefore weak evidence for them. Holding back 8 of 9 sound documents shows the price.

**The models cope with new wording, but not well enough to work alone.** They held back a third or more of the sound documents. They also gave a few wrong values that looked plausible.

**There is no clear winner between the two models.** They are one field apart on the held-out set. gemini-3.5-flash-lite had more correct citations, and gemini-2.5-flash held back fewer sound documents. With 16 documents, differences of this size may be chance.

**A right citation is not a right reading.** The citation check proves that the quoted words exist. It does not prove that they mean what the model says.

## How the models were chosen

The choice depended on availability, before any score was seen. gemini-3.8-flash and gemini-3.7-flash were overloaded that day. gemini-3.6-flash was tried twice. The free quota stopped it once and an overloaded service the second time, so it has no score. When a provider keeps refusing, the benchmark [stops without a partial score](../backend/evaluation/pacing.py), because it would be measuring the service and not the model.

## What changed after the first runs

The first run of gemini-2.5-flash also read 120 of 124 held-out fields. Looking at its mistakes exposed two faults in this project:

- **In the engine.** A fixed start rule recorded beside a separate delay for late arrival was calculated. It now blocks as contradictory.
- **In the benchmark.** It compared the final exposure, which never goes below zero, so a wrong reading could match by accident. It now compares the amounts on both sides.

Both were fixed before the runs reported here, and the prompt was not changed. gemini-2.5-flash was run in full three times that day:

| Run | Held-out fields read exactly | Note |
|---|---:|---|
| First | 120/124 | Before the two fixes above |
| Second | 113/124 | Not used: the computer went to standby in the middle, and one document was lost to that |
| Third | 120/124 | Reported in the tables |

The rules had one fix after their first held-out run: they had proposed ordinary words as the name of a port. The number of fields they read exactly did not change.

This means the held-out set is no longer completely unseen. The faults were general ones, but they were found by looking at these documents.

## Limits

- 24 documents are few. One document more or less moves some of these ratios by more than ten percentage points.
- The documents are short, clean and synthetic. Real contracts are longer, messier and often scanned.
- The same author wrote the documents, the labels and the rules. Nobody else has checked the labels.
- Results vary between runs. Each column shows one run, not an average.
- An amendment is given to the model as if it were a full agreement, so the separate instructions for amendments are not measured.
- Only two models from one provider were scored. How they respond to hidden instructions was not measured.
- The raw output of each run is saved locally and is not in this repository.

## Run it yourself

From the `backend` folder, the rules need neither a model nor a database:

```sh
uv run python -m evaluation.run --method pattern --details
```

A model run needs the database and the model settings described in the [README](../README.md#live-extraction). It sends the documents to the provider and may cost money:

```sh
uv run python -m evaluation.run --method model --details
```

[Continuous integration](../.github/workflows/quality.yml) runs the rules benchmark on every push to the main branch and on every pull request. This shows that the benchmark still works. It does not enforce a minimum score.
