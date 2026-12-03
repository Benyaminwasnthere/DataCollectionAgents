# Simple Airplane Image Collection Pipeline

A lightweight, 3-step pipeline designed to continuously discover new aircraft types, download images, deduplicate them via hashing, and verify them with Moondream.

## System Architecture

| Step / Agent | Primary Job | Tool / Model Stack |
| :--- | :--- | :--- |
| **1. Explorer & Query Agent** | Picks new aircraft models/variants (e.g., *Boeing 747-8*, *Cessna 172*, *F-22 Raptor*) to keep expanding the library and generates search queries. | Lightweight LLM (e.g., Gemini Flash / Llama 3) + Search API (Brave / Serper) |
| **2. Downloader & Deduplicator** *(Python Script)* | Scrapes/downloads raw images from search results and drops exact or near-identical duplicates before running any vision model. | `httpx` / `aiohttp` + `imagehash` (perceptual hashing) |
| **3. Vision Gatekeeper Agent** | Checks each unique image with a simple binary prompt: *"Is there an airplane in this image? Answer yes or no."* Keeps `yes`, deletes `no`. | **Moondream** (local VLM) |

---

## Simple Workflow Loop

1. **Discover:** Explorer Agent picks an uncollected plane model from an aviation list/wiki and creates 3–5 search queries.
2. **Fetch & Hash:** Python script downloads candidate images, computes perceptual hashes (`phash`), and discards duplicates against existing library hashes.
3. **Verify:** Moondream inspects each surviving image. If it confirms an airplane is present, the image is saved into `dataset/<aircraft_model>/`.
4. **Repeat:** Loop back to Step 1 for the next aircraft type.