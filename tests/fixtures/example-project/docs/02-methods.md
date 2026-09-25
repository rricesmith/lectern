# Methods

Each station is a weatherproof camera on a short mast, aimed across the lake so that the far shore sits near the top of the frame. The mast height and the aim were fixed at installation and were not changed when a camera was replaced (Figure: camera-map).

Photographs are taken on the hour from the first of October to the end of January. The camera stores each image locally and sends a reduced copy over a cellular link once a day, which is the copy we classify.

A classifier labels every image as open water, partial ice, full ice, or unusable. Unusable images are those with fog, snow on the lens, or darkness, and they are dropped rather than guessed. About one image in five is unusable in an average week.

The onset date is the first day on which every usable image is labelled full ice, provided the same holds for the following two days. A single day of full ice followed by open water is recorded as a short freeze, not as onset.

The classifier was trained on images from two lakes and tested on the other four. Agreement with a human reader on the test lakes was high for open water and for full ice, and lower for partial ice, which is the hardest class to see.

The score for each image is the fraction of the visible surface that the classifier marks as ice:

$$
s = \frac{A_{\mathrm{ice}}}{A_{\mathrm{visible}}}
$$

| class | score range |
|-------|-------------|
| open water | below 0.1 |
| partial ice | 0.1 to 0.9 |
| full ice | above 0.9 |

The thresholds in the table were chosen before looking at the onset dates. Moving either threshold by a small amount shifts individual onset dates by at most one day, which is below the resolution we claim.

Two stations lost power for part of one winter. For those gaps we report no onset date at all rather than filling them from nearby lakes, because nearby lakes can freeze on quite different days.

## Figures

- **Figure camera-map** (`maps/sites.png`) — Map of the camera sites, with the reference lake marked at $x_0$.
- [Fig: ice-sweep — Candidate ice-cover plots for three thresholds] `sweep/`
- **[FIG: Station photo]** — Photo of a shore station in winter.
