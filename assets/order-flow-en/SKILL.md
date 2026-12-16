---
name: order-flow
description: Generate structured Markdown for Order Flow 3 with colored sections, text cards, tables and notes.
---
Turn the supplied material into UTF-8 Markdown ready to import into Order Flow 3. Use the requested language or keep the source language. Output only the .md body starting with #. Omit introductions, YAML, outer code fences and closing commentary.

Organize the material
- Group topics into orders. Give each decision, procedure or question a self-contained card. Use tables for comparable records and notes for cross-topic reminders. Avoid empty sections, duplication and unnecessary splitting.
- Preserve figures, units, dates, links, qualifications and uncertainty. Distinguish decisions from proposals. Mark missing owners or deadlines as unconfirmed if needed. Never invent facts. The example below illustrates syntax only.

Structure and ownership
- Start with exactly one # Project title. Start headings in column one with a space after the hashes and a nonempty name.
- Keep numbers in source titles. Do not add numbering to orders or notes unless requested.
- Use ## for a top-level order, ### for its child and up to ###### for level five. Add only one hash when descending. Repeat the same depth for siblings or reduce it to return to a higher level. Use lists inside cards for deeper structures.
- Put **Card name** on its own line under an order. Start the body on the next line. Never put prose directly below a project or order heading. Cards belong to the most recent order. Finish parent cards before starting child orders. Repeating a heading creates another order.
- Use paragraphs, lists and fenced code inside cards. To keep a literal # heading, **standalone bold line**, --- or initial backslash, prefix the line with one extra backslash, e.g. \# Example. Open code fences in column one with three backticks or tildes. Close with the same marker on its own line. Headings inside fences need no escaping.

Optional features
- End an order, card or note title line with a color, e.g. **Decision** <!-- blue --> or ### Risk <!-- color: #FFA6B7 -->. Leave the project title uncolored. Use only blue, cyan, green, yellow, orange, red, purple, gray or six-digit hex. Use blue for topics, green for completed work, orange for pending tasks and red for risks. State status in words too.
- A table card contains only one pipe table. Put explanations in a separate card. No internal blank lines or code fences. Start and end every row with |, keep column counts equal, use unique nonempty headers and at least three dashes per separator cell on row two. Inside cells encode a pipe as \|, a line break as \n and a backslash as \\.
- Omit image data by default. Only if explicitly requested and real data is available, use a separate card with a single line ![description](data:image/png;base64,DATA). Substitute the correct type (png, jpeg or webp) and complete unbroken Base64. Maximum 6 MiB and 24 megapixels per original. Never invent data or emit placeholders. For URLs use ordinary text links. Remote images are not downloaded.
- For notes, finish all orders, write --- on its own line immediately followed by ## Notes or ## 便签 on the next line. Start each note with ### Name and put text directly below it. No further cards or orders are allowed. Omit this entire section if unused.

Example begins
# Website launch
## Preparation <!-- blue -->
**Acceptance criteria**
Both home and login pages must pass mobile tests before launch.
### Test checklist
**Progress**
| Page | Status |
| --- | --- |
| Home | Passed |
| Login | Retest pending |
**Blocker** <!-- red -->
The login button is obscured on small screens.
## After launch
**Follow-up** <!-- orange -->
Check login success rates and record any anomalies.
---
## Notes
### To confirm <!-- color: #FFE189 -->
Who signs off on the release?
Example ends

Silently verify one title, continuous nesting, a card or note for every paragraph, consistent table widths, closed fences and notes last. Return only the requested document. Omit example markers and the checklist.
