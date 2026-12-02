#!/usr/bin/env python3
"""Unit tests for scripts/process_photos.py."""

import tempfile
import unittest
from pathlib import Path
from PIL import Image

from process_photos import (
    DEFAULT_FULL_MAX_PX,
    DEFAULT_THUMB_MAX_PX,
    collect_input_files,
    generate_data_snippet,
    process_batch,
    process_image,
    resize_long_edge,
    sanitize_project_slug,
    to_snake_case,
    to_title_case,
)


class TestNamingHelpers(unittest.TestCase):
    def test_to_snake_case_handles_spaces_case_and_accents(self):
        self.assertEqual(to_snake_case("Shinjuku Crosswalk"), "shinjuku_crosswalk")
        self.assertEqual(to_snake_case("Zócalo Gates"), "zocalo_gates")
        self.assertEqual(to_snake_case("The Piñata Strike"), "the_pinata_strike")
        self.assertEqual(to_snake_case("Elder's Song"), "elders_song")
        self.assertEqual(to_snake_case("Mid-Air  Flight!!"), "mid_air_flight")
        self.assertEqual(to_snake_case("   ___  "), "image")

    def test_to_title_case(self):
        self.assertEqual(to_title_case("shinjuku_crosswalk"), "Shinjuku Crosswalk")
        self.assertEqual(to_title_case("the_mask_in_shadows"), "The Mask In Shadows")

    def test_sanitize_project_slug_prevents_traversal(self):
        self.assertEqual(sanitize_project_slug("Lucha Libre"), "lucha-libre")
        self.assertEqual(sanitize_project_slug("2 de Octubre"), "2-de-octubre")
        self.assertEqual(sanitize_project_slug("../outside/path"), "outside-path")
        self.assertEqual(sanitize_project_slug("   "), "")


class TestResizeAndProcessing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.src_dir = self.root / "originals"
        self.out_dir = self.root / "processed_output"
        self.src_dir.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_resize_long_edge_landscape_and_portrait_without_upscaling(self):
        landscape = Image.new("RGB", (4000, 2667), (40, 80, 120))
        resized_l = resize_long_edge(landscape, 2048)
        self.assertEqual(resized_l.size[0], 2048)
        self.assertLessEqual(resized_l.size[1], 1366)

        portrait = Image.new("RGB", (2667, 4000), (120, 80, 40))
        resized_p = resize_long_edge(portrait, 800)
        self.assertEqual(resized_p.size[1], 800)
        self.assertLessEqual(resized_p.size[0], 534)

        small = Image.new("RGB", (600, 400), (10, 20, 30))
        resized_s = resize_long_edge(small, 2048)
        self.assertEqual(resized_s.size, (600, 400))

    def test_process_image_creates_copies_and_preserves_original(self):
        src = self.src_dir / "Zócalo Gates.png"
        Image.new("RGBA", (3600, 2400), (200, 50, 50, 180)).save(src)
        orig_bytes = src.read_bytes()

        photos_dir = self.out_dir / "photos"
        thumbs_dir = self.out_dir / "thumbnails"
        photos_dir.mkdir(parents=True)
        thumbs_dir.mkdir(parents=True)

        result = process_image(src, photos_dir, thumbs_dir)

        # Original must remain untouched
        self.assertEqual(src.read_bytes(), orig_bytes)

        # Outputs exist and use snake_case .jpg
        self.assertEqual(result.filename, "zocalo_gates.jpg")
        self.assertTrue(result.full_path.exists())
        self.assertTrue(result.thumb_path.exists())

        with Image.open(result.full_path) as full_img:
            self.assertEqual(full_img.format, "JPEG")
            self.assertEqual(max(full_img.size), DEFAULT_FULL_MAX_PX)
            self.assertEqual(full_img.size, (2048, 1365))

        with Image.open(result.thumb_path) as thumb_img:
            self.assertEqual(thumb_img.format, "JPEG")
            self.assertEqual(max(thumb_img.size), DEFAULT_THUMB_MAX_PX)
            self.assertEqual(thumb_img.size, (800, 533))

    def test_process_image_applies_exif_orientation(self):
        # Create a 3000x2000 image tagged with EXIF Orientation=6 (rotate 90 CW -> portrait 2000x3000)
        src = self.src_dir / "Rotated Shot.jpg"
        img = Image.new("RGB", (3000, 2000), (90, 90, 90))
        exif = img.getexif()
        exif[274] = 6  # Orientation: Rotate 90 CW
        img.save(src, format="JPEG", exif=exif)

        photos_dir = self.out_dir / "photos"
        thumbs_dir = self.out_dir / "thumbnails"
        photos_dir.mkdir(parents=True)
        thumbs_dir.mkdir(parents=True)

        result = process_image(src, photos_dir, thumbs_dir)
        with Image.open(result.full_path) as full_img:
            # Should now be portrait (height > width)
            self.assertGreater(full_img.size[1], full_img.size[0])
            self.assertEqual(full_img.size[1], DEFAULT_FULL_MAX_PX)

    def test_process_batch_handles_collisions_and_project_subdir(self):
        img1 = self.src_dir / "Street Shot.jpg"
        img2 = self.src_dir / "street_shot.png"
        Image.new("RGB", (2400, 1600), (10, 20, 30)).save(img1)
        Image.new("RGB", (1600, 2400), (30, 20, 10)).save(img2)

        results = process_batch([img1, img2], self.out_dir, project="japan")
        self.assertEqual(len(results), 2)
        names = [r.filename for r in results]
        self.assertEqual(names, ["street_shot.jpg", "street_shot_2.jpg"])
        self.assertTrue((self.out_dir / "photos" / "japan" / "street_shot.jpg").exists())
        self.assertTrue((self.out_dir / "thumbnails" / "japan" / "street_shot_2.jpg").exists())

        snippet = generate_data_snippet(results, "japan")
        self.assertIn("assets/photos/japan/street_shot.jpg", snippet)
        self.assertIn("assets/thumbnails/japan/street_shot.jpg", snippet)

    def test_collect_input_files_filters_hidden_and_unsupported(self):
        valid = self.src_dir / "good.jpg"
        hidden = self.src_dir / ".DS_Store"
        txt = self.src_dir / "notes.txt"
        Image.new("RGB", (100, 100)).save(valid)
        hidden.write_text("junk")
        txt.write_text("hello")

        collected = collect_input_files([self.src_dir])
        self.assertEqual(collected, [valid.resolve()])


if __name__ == "__main__":
    unittest.main()
