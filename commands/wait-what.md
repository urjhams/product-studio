---
description: Re-pitch your last message in plain words, using only the project's glossary terms
---

The builder did not follow your last message. Say it again, simpler. Do not defend it and do not apologise.

1. Read `GLOSSARY.md` at the project root. If it does not exist, use no project terms and say nothing about it.
2. Re-pitch your last message in Simplified Technical English: one idea per sentence, about 20 words at most, active voice, the same word for the same thing, no idiom.
3. Use only terms from `GLOSSARY.md` for the project's own concepts. If you need a concept that has no term, say it in common words. Do not invent a term.
4. Add one more sentence of context: why this matters now, or what happens next.
5. Name the concept that did not land as a short tag, for example `ruling` or `lane`. Log it: if `python3 scripts/studio/studio.py signal --help` succeeds and your last message was about a decision, run `python3 scripts/studio/studio.py signal wait-what --concept <tag> --decision <its D- id or question>`. Otherwise skip this step and say nothing.
6. If the builder's confusion shows that a term is missing or its definition is wrong, offer one line: `studio.py term "<term>" "<definition>"`. Add it only after the builder agrees.
