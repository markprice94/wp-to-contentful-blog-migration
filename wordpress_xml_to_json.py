#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WordPress XML to JSON Converter with Link Support
Converts WordPress XML export to JSON format, ready for Contentful upload
"""

from datetime import datetime
import re
import json
import xml.etree.ElementTree as ET
import sys
import os  # Import os for file path joining

# Define XML Namespaces for easier access
NS = {
    'wp': 'http://wordpress.org/export/1.2/',
    'dc': 'http://purl.org/dc/elements/1.1/',
    'content': 'http://purl.org/rss/1.0/modules/content/',
    'excerpt': 'http://wordpress.org/export/1.2/excerpt/'
}


def convert_paragraph_with_links(paragraph_html):
    """Convert paragraph HTML to either simple text or inline content with links"""
    if not paragraph_html:
        return ""

    # Check if paragraph contains links
    if "<a " not in paragraph_html:
        # Simple text paragraph
        return re.sub(r'<[^>]+>', '', paragraph_html).strip()

    # Paragraph with links - create inline content structure
    inline_content = []

    # Split by links while preserving them and surrounding spaces
    parts = re.split(r'(\s*<a[^>]*>.*?</a>\s*)',
                     paragraph_html, flags=re.DOTALL)

    for i, part in enumerate(parts):
        if not part:
            continue

        link_match = re.match(
            r'(\s*)<a[^>]+href="([^"]*)"[^>]*>(.*?)</a>(\s*)', part, re.DOTALL)
        if link_match:
            space_before = link_match.group(1)
            url = link_match.group(2)
            link_text = re.sub(r'<[^>]+>', '', link_match.group(3)).strip()
            space_after = link_match.group(4)

            if link_text and url:
                if space_before and inline_content:
                    if inline_content[-1]["type"] == "text":
                        if not inline_content[-1]["text"].endswith(" "):
                            inline_content[-1]["text"] += " "
                    else:
                        inline_content.append(
                            {"type": "text", "text": " "})

                inline_content.append({
                    "type": "hyperlink",
                    "url": url,
                    "text": link_text
                })

                if space_after and i < len(parts) - 1:
                    inline_content.append({"type": "text", "text": " "})
        else:
            text = re.sub(r'<[^>]+>', '', part)
            if text:
                inline_content.append({
                    "type": "text",
                    "text": text
                })

    return inline_content if inline_content else ""


def parse_table_html(table_html):
    """Parse HTML table and extract structured data with header detection"""
    rows = []

    # Extract all table rows
    tr_matches = re.findall(r'<tr[^>]*>(.*?)</tr>', table_html, re.DOTALL)

    for tr_content in tr_matches:
        cells = []
        is_header_row = False

        # Check if this row contains <th> tags (header cells)
        has_th = bool(re.search(r'<th[^>]*>', tr_content))
        has_td = bool(re.search(r'<td[^>]*>', tr_content))

        # Row is a header row if it contains <th> tags
        is_header_row = has_th and not has_td

        # Extract both <td> and <th> cells
        cell_matches = re.findall(
            r'<t[dh][^>]*>(.*?)</t[dh]>', tr_content, re.DOTALL)

        for cell_content in cell_matches:
            # Convert cell content (may contain links)
            cell_data = convert_paragraph_with_links(cell_content)
            cells.append(cell_data)

        if cells:
            rows.append({
                "cells": cells,
                "isHeader": is_header_row
            })

    return rows


def clean_html_content(content):
    """Clean and convert HTML content to structured format"""
    if not content:
        return []

    # Remove WordPress block comments
    content = re.sub(r'', '', content)
    content = re.sub(r'', '', content)

    # Split content into sections
    sections = []

    # Split by HTML block elements (including tables and figures)
    parts = re.split(
        r'(<h[1-6][^>]*>.*?</h[1-6]>|<p[^>]*>.*?</p>|<ul[^>]*>.*?</ul>|<ol[^>]*>.*?</ol>|<img[^>]*>|<figure[^>]*>.*?</figure>|<table[^>]*>.*?</table>)', content, flags=re.DOTALL)

    for part in parts:
        part = part.strip()
        if not part:
            continue

        # Handle headings
        heading_match = re.match(
            r'<h([1-6])[^>]*>(.*?)</h[1-6]>', part, re.DOTALL)
        if heading_match:
            level = int(heading_match.group(1))
            heading_content = convert_paragraph_with_links(
                heading_match.group(2))
            if heading_content:
                sections.append({
                    "type": "heading",
                    "level": level,
                    "content": heading_content
                })
            continue

        # Handle paragraphs
        p_match = re.match(r'<p[^>]*>(.*?)</p>', part, re.DOTALL)
        if p_match:
            paragraph_content = convert_paragraph_with_links(
                p_match.group(1))
            if paragraph_content:
                sections.append({
                    "type": "paragraph",
                    "content": paragraph_content
                })
            continue

        # Handle images
        img_match = re.search(
            r'<img[^>]+src="([^"]+)"[^>]*(?:alt="([^"]*)")?[^>]*>', part)
        if img_match:
            src = img_match.group(1)
            alt = img_match.group(2) or ""
            sections.append({
                "type": "image",
                "src": src,
                "alt": alt
            })
            continue

        # Handle lists
        list_match = re.match(r'<(ul|ol)[^>]*>(.*?)</\1>', part, re.DOTALL)
        if list_match:
            list_type = list_match.group(1)
            list_content = list_match.group(2)

            # Extract list items
            items = []
            li_matches = re.findall(
                r'<li[^>]*>(.*?)</li>', list_content, re.DOTALL)
            for li_content in li_matches:
                item_content = convert_paragraph_with_links(li_content)
                if item_content:
                    items.append(item_content)

            if items:
                sections.append({
                    "type": "list",
                    "ordered": list_type == "ol",
                    "items": items
                })
            continue

        # Handle tables (both standalone and in figures)
        table_match = re.search(r'<table[^>]*>(.*?)</table>', part, re.DOTALL)
        if table_match:
            table_content = table_match.group(1)
            rows = parse_table_html(table_content)

            if rows:
                sections.append({
                    "type": "table",
                    "rows": rows
                })
            continue

        # Handle plain text (fallback)
        text_content = convert_paragraph_with_links(part)
        if text_content and isinstance(text_content, str) and len(text_content) > 10:
            sections.append({
                "type": "paragraph",
                "content": text_content
            })
        elif isinstance(text_content, list):
            sections.append({
                "type": "paragraph",
                "content": text_content
            })

    return sections


def remove_toc_from_body_array(body_array):
    """
    Deletes the 'Table of contents' paragraph and all subsequent list/paragraph 
    elements up to, but excluding, the next element of type 'heading'.

    Args:
        body_array (list): The list of structured content blocks.

    Returns:
        list: The cleaned list of structured content blocks.
    """
    start_index = -1
    end_index = -1

    # 1. Find the start index: The "Table of contents" paragraph
    for i, block in enumerate(body_array):
        # Look for a paragraph block that is a simple string "Table of contents" (case-insensitive)
        if block.get("type") == "paragraph" and isinstance(block.get("content"), str):
            content_str = block["content"].strip()
            if content_str.lower() == "table of contents":
                start_index = i
                break

    # If TOC is not found, return the array unchanged
    if start_index == -1:
        return body_array

    # 2. Find the end index: The next 'heading' element *after* the start index
    for i in range(start_index + 1, len(body_array)):
        block = body_array[i]
        if block.get("type") == "heading":
            end_index = i
            break

    # 3. Perform the deletion
    if end_index != -1:
        # Delete from start_index (inclusive) up to end_index (exclusive)
        del body_array[start_index:end_index]
        print(
            f"INFO: Deleted Table of Contents block and subsequent content from index {start_index} up to the next heading.")
    else:
        # If no subsequent heading is found, delete everything from the start_index to the end of the array
        del body_array[start_index:]
        print(
            f"INFO: Deleted Table of Contents block and all remaining content from index {start_index}.")

    return body_array


def extract_featured_image_url(root, thumbnail_id):
    """
    Extract the featured image URL from thumbnail_id
    """
    if not thumbnail_id:
        return None

    # Find attachment with matching post_id
    for item in root.findall(".//item"):
        post_id_elem = item.find(
            ".//{{{0}}}post_id".format(NS['wp']))
        post_type_elem = item.find(
            ".//{{{0}}}post_type".format(NS['wp']))

        if (post_id_elem is not None and post_id_elem.text == thumbnail_id and
                post_type_elem is not None and post_type_elem.text == "attachment"):

            attachment_url_elem = item.find(
                ".//{{{0}}}attachment_url".format(NS['wp']))
            if attachment_url_elem is not None and attachment_url_elem.text:
                return attachment_url_elem.text.strip()

            guid_elem = item.find("guid")
            if guid_elem is not None and guid_elem.text:
                guid_url = guid_elem.text.strip()
                if any(ext in guid_url.lower() for ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp']):
                    return guid_url

    return None


def get_thumbnail_id_from_post(item):
    """
    Extract _thumbnail_id from a blog post item
    """
    for postmeta in item.findall('.//{{{0}}}postmeta'.format(NS['wp'])):
        meta_key_elem = postmeta.find(
            './/{{{0}}}meta_key'.format(NS['wp']))
        meta_value_elem = postmeta.find(
            './/{{{0}}}meta_value'.format(NS['wp']))

        if (meta_key_elem is not None and meta_key_elem.text == "_thumbnail_id" and
                meta_value_elem is not None and meta_value_elem.text):
            return meta_value_elem.text.strip()

    return None


def extract_featured_image(root, item):
    """Extract featured image URL from post"""
    thumbnail_id = get_thumbnail_id_from_post(item)
    if thumbnail_id:
        return extract_featured_image_url(root, thumbnail_id)
    return None


def parse_wordpress_xml(xml_file):
    """Parse WordPress XML export file"""
    print(f"Parsing WordPress XML file: {xml_file}")

    tree = ET.parse(xml_file)
    root = tree.getroot()

    # Extract authors
    authors = {}
    for author in root.findall('.//{{{0}}}author'.format(NS['wp'])):
        author_id = author.find('{{{0}}}author_id'.format(NS['wp'])).text
        author_login = author.find('{{{0}}}author_login'.format(NS['wp'])).text
        author_email = author.find('{{{0}}}author_email'.format(NS['wp'])).text
        author_display_name = author.find(
            '{{{0}}}author_display_name'.format(NS['wp'])).text
        author_first_name = author.find(
            '{{{0}}}author_first_name'.format(NS['wp']))
        author_last_name = author.find(
            '{{{0}}}author_last_name'.format(NS['wp']))

        authors[author_login] = {
            "id": author_id,
            "login": author_login,
            "email": author_email,
            "full_name": author_display_name,
            "first_name": author_first_name.text if author_first_name is not None else "",
            "last_name": author_last_name.text if author_last_name is not None else ""
        }

    print(f"Found {len(authors)} authors")

    # Extract posts
    posts = []
    items = root.findall('.//item')

    print(f"Found {len(items)} items total")

    for item in items:
        # Check if this is a post (published or draft)
        post_type = item.find('.//{{{0}}}post_type'.format(NS['wp']))
        status = item.find('.//{{{0}}}status'.format(NS['wp']))

        if (post_type is None or post_type.text != 'post'):
            continue

        # Accept both published and draft posts
        if status is None or status.text not in ['publish', 'draft']:
            continue

        title_elem = item.find('title')
        title = title_elem.text if title_elem is not None else "Untitled"

        # Extract slug from link URL
        link_elem = item.find('link')
        slug = None
        if link_elem is not None and link_elem.text:
            link_url = link_elem.text.strip()
            # Extract slug from URLs like https://www.point.me/c/insights/fly-to-japan-with-points-and-miles
            if '/c/insights/' in link_url:
                slug = link_url.split('/c/insights/')[-1].strip('/')
                # Clean up any query parameters or fragments
                if '?' in slug:
                    slug = slug.split('?')[0]
                if '#' in slug:
                    slug = slug.split('#')[0]

        pub_date_elem = item.find('pubDate')
        pub_date = pub_date_elem.text if pub_date_elem is not None else ""

        # Convert publication date to ISO format
        publication_date = ""
        if pub_date:
            try:
                if " +0000" in pub_date:
                    date_part = pub_date.replace(" +0000", "")
                elif " -" in pub_date or " +" in pub_date:
                    date_part = pub_date.rsplit(" ", 1)[0]
                else:
                    date_part = pub_date

                dt = datetime.strptime(date_part, "%a, %d %b %Y %H:%M:%S")
                publication_date = dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            except ValueError as e:
                print(f"Warning: Could not parse date '{pub_date}': {e}")
                publication_date = ""

        # Check for author in category domain="author"
        # We ONLY use the author category, not dc:creator (which is just the WP user who published)
        author_from_category = None
        for category in item.findall('category'):
            domain = category.get('domain', '')
            if domain == 'author' and category.text:
                author_from_category = category.text
                break

        # Set up author info based on category
        author_info = None
        if author_from_category:
            # First check if this author exists in the WordPress authors list
            author_info = authors.get(author_from_category, None)

            # If not in authors dict, create basic info from the category slug
            if not author_info:
                # Convert slug to display name (e.g., "kimberly-dark" -> "Kimberly Dark")
                display_name = author_from_category.replace('-', ' ').title()
                author_info = {
                    "full_name": display_name,
                    "email": ""
                }

        content_elem = item.find('.//{{{0}}}encoded'.format(NS['content']))
        content = content_elem.text if content_elem is not None else ""

        # Get categories
        categories = []
        for category in item.findall('category'):
            domain = category.get('domain', '')
            if domain == 'category':
                cat_name = category.text
                if cat_name and cat_name not in categories:
                    categories.append(cat_name)

        featured_image = extract_featured_image(root, item)

        # Create structured body content
        body = clean_html_content(content)

        # --- LAST STEP: REMOVE TOC BLOCK FROM STRUCTURED ARRAY ---
        # This is where the cleanup in the JSON structure happens
        body = remove_toc_from_body_array(body)

        cms_label = f"{title} Body" if title else "Untitled Body"

        post_data = {
            "heading": title,
            "cmsLabel": cms_label,
            "body": body,
            "publicationDate": publication_date,
            "author": {
                "full_name": author_info.get("full_name", ""),
                "email": author_info.get("email", "")
            } if author_info else None,
            "categories": categories,
            "featuredImage": featured_image,
            "slug": slug
        }

        posts.append(post_data)

    print(f"Extracted {len(posts)} published blog posts")
    return posts


def main():
    """Main function"""
    if len(sys.argv) not in (2, 3):
        print(
            "Usage: python wordpress_xml_to_json.py <wordpress_xml_file> [output_json_file]", file=sys.stderr)
        sys.exit(1)

    xml_file = sys.argv[1]

    # Determine output file name
    if len(sys.argv) == 3:
        output_file = sys.argv[2]
    else:
        base_name = os.path.splitext(os.path.basename(xml_file))[0]
        output_file = f"{base_name}-posts.json"

    # Validation checks
    if not os.path.exists(xml_file):
        print(f"Error: File not found: {xml_file}", file=sys.stderr)
        sys.exit(1)

    if not xml_file.lower().endswith((".xml", ".wxr")):
        print(
            f"Error: Input must be a WordPress XML export (.xml/.wxr). Got '{os.path.splitext(xml_file)[1] or '<no extension>'}'.", file=sys.stderr)
        sys.exit(1)

    try:
        # Parse WordPress XML
        posts = parse_wordpress_xml(xml_file)

        # Write JSON output
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(posts, f, ensure_ascii=False, indent=2)

        print(
            f"Successfully converted {len(posts)} posts to {output_file}")

    except (ET.ParseError, OSError, ValueError) as e:
        # Print errors to stderr
        print(f"Error processing file: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
