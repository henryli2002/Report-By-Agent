#!/usr/bin/env python3
import os
import json
import shutil
from pathlib import Path


def merge_images_in_directory(target_dir: Path):
    """
    Recursively find all *_images directories in target_dir,
    move their contents into a shared 'images' directory alongside them,
    and update a mapping JSON file to track which paper each image came from.
    """
    if not target_dir.exists():
        print(f"Directory not found: {target_dir}")
        return

    # Find all *_images directories
    image_dirs = list(target_dir.rglob("*_images"))

    for img_dir in image_dirs:
        if not img_dir.is_dir():
            continue

        parent_dir = img_dir.parent
        shared_images_dir = parent_dir / "images"
        mapping_file = parent_dir / "image_mapping.json"

        # The paper name is the directory name without the '_images' suffix
        paper_name = img_dir.name[:-7]

        shared_images_dir.mkdir(exist_ok=True)

        # Load existing mapping if it exists
        mapping = {}
        if mapping_file.exists():
            try:
                mapping = json.loads(mapping_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                print(
                    f"Warning: Could not parse existing {mapping_file}. Creating new."
                )

        moved_count = 0
        # Move all files from *_images to images/
        for item in img_dir.iterdir():
            if item.is_file():
                dest_path = shared_images_dir / item.name

                # Copy instead of move, then we'll delete the whole dir later
                shutil.copy2(item, dest_path)

                # Update mapping
                mapping[item.name] = paper_name
                moved_count += 1

        # Save updated mapping
        if moved_count > 0:
            mapping_file.write_text(
                json.dumps(mapping, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(
                f"Moved {moved_count} images from '{img_dir.name}' to '{shared_images_dir}'"
            )
            print(f"Updated mapping for '{paper_name}' in {mapping_file}")

        # Remove the now-empty *_images directory
        shutil.rmtree(img_dir, ignore_errors=True)
        print(f"Deleted directory: {img_dir}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Merge *_images directories into shared images/ directories."
    )
    parser.add_argument(
        "directory", type=str, help="The root directory to scan (e.g., topics/)"
    )
    args = parser.parse_args()

    target = Path(args.directory)
    merge_images_in_directory(target)
    print("Done.")
