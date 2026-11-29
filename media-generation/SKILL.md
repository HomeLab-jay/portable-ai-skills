---
name: media-generation
description: "When the user wants to see real photos or videos of something, or wants an original image or video made: search before generate, GenerateImage/GenerateVideo with references, confirm long video"
version: 2.0.0
category: media
tags: [image, photo, picture, video, generate, art, media, web-images, web-videos]
status: published
confidence: 0.85
source: custom
created: "2026-11-28T00:00:00Z"
updated: "2026-11-28T00:00:00Z"
---

## When to Use

When the user wants to see real photos or videos of something, or wants an original image or video made: search before generate, GenerateImage/GenerateVideo with references, confirm long video.

## Decide first: find or make?

1. **"Show me / find / what does X look like / any pics of X":** the user wants real things, so search. Use WebSearch (or a browser helper for image-heavy sites) and show only images or links that a tool actually returned. Never generate a picture to stand in for a real place, product, person or event.
2. **"Find / watch a video of X":** search and return the real links. Never generate a video for a lookup.
3. **"Make / draw / design / generate an image of X":** use GenerateImage.
   - For a real, well-known person, place, product or artwork, first find and pass reference photos so the result looks right.
   - To edit the user's own picture, pass their file as the input instead of describing it.
4. **"Make a video / clip of X":** use GenerateVideo, for filmed-looking footage only.
   - Slides, charts, captions, text animations and motion graphics are not footage. Build those with code on the box (HTML/CSS, ffmpeg) instead.
   - Video is slow and uses more of the plan than an image. If the request is open-ended, or calls for several clips or more than about 10 seconds, confirm the length, aspect ratio and count in one short question first.
5. **Ambiguous** ("give me a picture of a cabin in snow"): if a real photo would do, search first and offer to generate.

## Prompt hygiene

- Write a concrete prompt: subject, setting, style, lighting, framing and aspect ratio. Keep the user's exact words for anything they named.
- No real private people (family, coworkers) unless the user supplied their photo and asked for it.
- Follow the tool's safety policy. If a request is refused, say so plainly and offer a safe alternative. Never try to slip around it by rewording.

## Delivering

- Send the file the tool returned, or embed its returned URL. Never invent, guess or rebuild a URL.
- Put it where the user asked: an attachment in chat, a Page, a document, or their Drive. Name the file meaningfully.
- One good result beats many: generate one, or a small set when the user wants options, then refine from their feedback.

## Verification

- Lookups show real search results; nothing was generated in their place.
- Every generated file came from a real GenerateImage or GenerateVideo call.
- Any video request that was long or open-ended was confirmed before generating.
