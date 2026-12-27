# Before and after satellite images in the site card

Date: 2026-12-27. Base commit: e682733. Issue: #185. Status: approved by Giuseppe Zileni on 2026-12-27.

## Why

The site card says in words and in a chart that vegetation was removed from a certain month. A reader who does not
know what a vegetation index is cannot see it. Two pictures of the same place, before the works and today, show it
at a glance.

## Requirements

- R1. The card shows a pair of Sentinel-2 images for each site whose building check found a month of vegetation
  removal and whose footprint is at least 1500 m² (assumption). In the published snapshot: 11 sites of 72.
- R2. Both images show the same square, 1 km wide and centred on the site, in natural colours, at the sensor's 10 m
  detail, with the site's OpenStreetMap outline drawn on top. The card says that the outline is today's.
- R3. "Before" comes from the last May–September season that ended before the month of removal; "after" from the
  last complete May–September season. If that season is not later than the month of removal, no pair is shown.
- R4. Each image is one single day: the most recent of the season with at least 98% of the square free of clouds,
  shadows and snow (assumption). The day is always visible next to the image.
- R5. If no day qualifies or the service does not answer, no pair is shown and the card says that the images are
  not available, separately from the result of the check.
- R6. Next to the images the card says that they show the surface: not what is inside the building, not its
  emissions. The Copernicus attribution with the year of each image is always visible.
- R7. The images are saved by the pipeline and published with the snapshot. The browser never contacts Copernicus;
  the page needs no credentials and no new domain.
- R8. An image already saved is kept while the site's position, outline and image settings stay the same. "Before"
  is read once; "after" once a year, when a new season is complete. A failed reading keeps the previous image.
- R9. Texts, dates and the images' alternative text are in Italian and English. On a phone the images stack without
  horizontal scrolling.

## Acceptance

- R1, R3: tests of the pure functions that choose sites and seasons, on published and boundary values.
- R4: test on a recorded answer with clear, cloudy and incomplete days.
- R5, R8: tests with a stopped service, a second run and a new season.
- R2, R6, R7, R9: page test on the card, in both languages; check of the public page after publication.
- A run with and without images gives identical estimates and verification statuses.
- Weight: a test stops an image over 60 KB.
- Trial on real data, 2026-12-27, all 13 sites with a month of removal: a clear day was found for all 26 images,
  24–28 KB each, 52 requests and 5.1 processing units in total. The change is visible at 11 sites; it is not at the
  two under 1500 m² (w919169883, 1081 m²; w1115952168, 1451 m²). Final code on the 11
  sites: 22 images, none failed, 0.57 MB, 6.8 processing units, on a snapshot of 2.6 MB; a second run reads nothing.

## Must not happen

- Images presented as proof that a site is a data centre, is in service or emits (P1).
- A missing image read as "no building" or "nothing changed" (P6).
- Images entering the estimate or the verification status.
- New copies of unchanged images added to the repository every month.

## Decisions

- Only sites with a detected change (proposed by Claude, to be approved). For the others two similar pictures would
  add weight and say nothing. Discarded: every site with an outline.
- May–September for both images, so that they are compared in a similar season. Cultivated fields still change
  colour with the crop, and the card says so.
- One real day, not a monthly mosaic: a mosaic has no single date to show.
- Two images side by side. Discarded: a sliding comparison, harder to use with a keyboard and on a phone.
- Images are not enlarged by inventing detail: at 10 m a small building is a few pixels.

## Sources

- Copernicus Sentinel-2 L2A through the Copernicus Data Space Ecosystem, already used by the project:
  https://dataspace.copernicus.eu/terms-and-conditions. Attribution: "Contains modified Copernicus Sentinel data
  [Year]". Read 2026-12-27.
- Site outlines: OpenStreetMap, ODbL.

## Out of scope

- Aerial photos or commercial images with more detail.
- Sites mapped as a point, time-lapses, and images for countries other than Italy.
- The Copernicus logo (separate pull request).
