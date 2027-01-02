# Portraits

Maren (the tutor, five faces) and the nineteen people in `luft/opponents/roster.py`. All are invented adults; none is
drawn after a real person. 512 px square WebP, at most 60 KB, in three inks: `#15323B`, `#E39A2D`, `#F3EFE4`.

## How they were made

* Drawings: `microsoft/mai-image-2.7-flash` through OpenRouter, 1024 px, one picture per person.
* Maren's `listening`, `thinking`, `amused` and `concerned` faces: the same model, editing the calm drawing.
* Finishing: `tools/portraits.py` maps each drawing to the three inks, adds print grain and crops to a common eye line
  and face size. The raw drawings are not kept in the repository.

The model is a hosted, proprietary model, not an open-weights one. Its output is used under the OpenRouter terms of
service and the model provider's terms; no open licence is attached to the pictures by the provider.

## Shared prompt

> Linocut portrait illustration, three-ink risograph print: deep teal-black ink, warm amber ochre ink, off-white paper,
> nothing else. Bold flat shapes, carved gouge-line shading, visible print grain. Head and shoulders, face large in
> frame, centred, three-quarter view, eyes looking slightly towards the viewer. The background is completely flat blank
> off-white with no strokes, no lines and no objects; no frame, no border, no lettering, no signature. Characterful and
> warm with dry humour, an invented adult, not cute, not photographic. Subject: *(one description per person, after the
> `look` in the roster)*

Edit prompt for Maren:

> Edit this linocut portrait. Keep exactly the same woman, the same drawing style, inks, hair, glasses, jumper,
> framing, size, position and plain background. Change only this: *(the expression)*

## Adding or redoing someone

Put a 1024 px PNG named after the person's id in a folder with the others, add or update their landmarks in `FACES`,
and run `uv run --with pillow --with numpy tools/portraits.py FOLDER`.
