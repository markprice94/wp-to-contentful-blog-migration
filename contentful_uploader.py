#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Contentful Management API Uploader for Python 3.13
Uploads blog posts from JSON file to Contentful space
"""

import json
from urllib import request, error
import ssl
import sys
import time
import os
from datetime import datetime
from urllib.parse import quote as urllib_quote
import re
import mimetypes
import argparse
import html

# Simple function to load environment variables from .env.local


def load_env_file(filepath='.env.local'):
    if os.path.exists(filepath):
        with open(filepath, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    # Remove quotes if present
                    value = value.strip().strip('"').strip("'")
                    os.environ[key.strip()] = value


# Load environment variables
load_env_file()

# Contentful Configuration - KEEP THESE AS STRINGS
SPACE_ID = os.getenv("SPACE_ID")
ENVIRONMENT = os.getenv("ENVIRONMENT")
CMA_TOKEN = os.getenv("CMA_TOKEN")
CONTENT_TYPE_ID = "component"

# Base URL for Contentful Management API
BASE_URL = (
    f"https://api.contentful.com/spaces/{SPACE_ID}/environments/{ENVIRONMENT}"
)


# --- Core HTTP Functions ---

def create_ssl_context():
    """Create SSL context for modern Python 3 requests"""
    return ssl.create_default_context()


def make_request(url, method="GET", data=None, headers=None):
    """Make HTTP request using urllib.request with proper error handling"""
    if headers is None:
        headers = {}

    # Add required headers
    headers["Authorization"] = "Bearer " + CMA_TOKEN
    headers["Content-Type"] = "application/vnd.contentful.management.v1+json"

    # Prepare data for request
    if data is not None:
        data = json.dumps(data).encode("utf-8")

    # Create request object
    req = request.Request(url, data=data, headers=headers, method=method)

    try:
        # Open URL with SSL context
        context = create_ssl_context()
        response = request.urlopen(req, context=context)

        response_data = response.read().decode("utf-8")
        return json.loads(response_data)

    except error.HTTPError as e:
        error_body = e.read().decode("utf-8")
        print(f"HTTP Error {e.code}: {e.reason}")
        print(f"Error body: {error_body}")

        # Handle specific error cases
        if e.code == 409:
            print("Entry with this ID already exists. Try running the script again to create with a new timestamp.")
        elif e.code == 422:
            print("Validation error - check the data format and field types.")
        elif e.code == 401:
            print("Authentication failed - check your CMA token.")
        elif e.code == 404:
            print("Space or environment not found - check your space ID and environment.")

        return None
    except Exception as e:
        print(f"Request failed: {e}")
        return None


# --- Content Cleaning and Conversion Functions (FIXED TOC LOGIC) ---

def remove_table_of_contents(content):
    """
    CORRECTLY REMOVES the "Table of contents" paragraph and the 
    immediately following ordered list.
    """
    if not content:
        return content

    # The pattern matches:
    # 1. <p> tag containing "Table of contents" (case-insensitive)
    # 2. Optional whitespace/newlines (\s*)
    # 3. <ol> tag containing at least one <a> tag

    # We use a single capturing group to capture the entire block to be removed.
    toc_pattern = (
        # <p>...</p> + optional space
        r'(<p[^>]*>.*?Table\s+of\s+contents.*?<\/p>\s*'
        r'<ol[^>]*>.*?<\/ol>)'                           # <ol>...</ol> block
    )

    # Use re.DOTALL to match across newlines and re.IGNORECASE for case-insensitivity

    # Find the entire TOC block and replace it with an empty string.
    # The non-greedy search (.*?) is crucial.
    cleaned_content = re.sub(
        toc_pattern,
        '',
        content,
        flags=re.DOTALL | re.IGNORECASE,
        count=1  # Only replace the first occurrence (usually the only one)
    )

    if cleaned_content != content:
        print("INFO: Successfully removed Table of Contents block.")
        return cleaned_content.strip()

    return content


def convert_paragraph_with_links(paragraph_html):
    """Convert paragraph HTML to either simple text or inline content with links"""
    if not paragraph_html:
        return ""

    if "<a " not in paragraph_html:
        # Decode HTML entities like &nbsp; &amp; etc.
        return html.unescape(re.sub(r'<[^>]+>', '', paragraph_html).strip())

    inline_content = []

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
            # Decode HTML entities in link text
            link_text = html.unescape(
                re.sub(r'<[^>]+>', '', link_match.group(3)).strip())
            space_after = link_match.group(4)

            if link_text and url:
                if space_before and inline_content:
                    if inline_content[-1]["type"] == "text":
                        if not inline_content[-1]["text"].endswith(" "):
                            inline_content[-1]["text"] += " "
                    else:
                        inline_content.append({"type": "text", "text": " "})

                inline_content.append({
                    "type": "hyperlink",
                    "url": url,
                    "text": link_text
                })

                if space_after and i < len(parts) - 1:
                    inline_content.append({"type": "text", "text": " "})
        else:
            # Decode HTML entities in plain text
            text = html.unescape(re.sub(r'<[^>]+>', '', part))
            if text:
                inline_content.append({
                    "type": "text",
                    "text": text
                })

    return inline_content if inline_content else ""


def clean_html_content(content):
    """Clean and convert HTML content to structured format"""
    if not content:
        return []

    # 1. REMOVE TABLE OF CONTENTS BLOCK (NEW/FIXED)
    content = remove_table_of_contents(content)

    # 2. REMOVE WORDPRESS BLOCK COMMENTS
    content = re.sub(r'', '', content)
    content = re.sub(r'', '', content)

    # Split content into sections
    sections = []

    # Split by HTML block elements
    parts = re.split(
        r'(<h[1-6][^>]*>.*?</h[1-6]>|<p[^>]*>.*?</p>|<ul[^>]*>.*?</ul>|<ol[^>]*>.*?</ol>|<img[^>]*>)', content, flags=re.DOTALL)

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
                sections.append(
                    {"type": "heading", "level": level, "content": heading_content})
            continue

        # Handle paragraphs
        p_match = re.match(r'<p[^>]*>(.*?)</p>', part, re.DOTALL)
        if p_match:
            paragraph_content = convert_paragraph_with_links(p_match.group(1))
            if paragraph_content:
                sections.append(
                    {"type": "paragraph", "content": paragraph_content})
            continue

        # Handle images
        img_match = re.search(
            r'<img[^>]+src="([^"]+)"[^>]*(?:alt="([^"]*)")?[^>]*>', part)
        if img_match:
            src = img_match.group(1)
            alt = img_match.group(2) or ""
            sections.append({"type": "image", "src": src, "alt": alt})
            continue

        # Handle lists
        list_match = re.match(r'<(ul|ol)[^>]*>(.*?)</\1>', part, re.DOTALL)
        if list_match:
            list_type = list_match.group(1)
            list_content = list_match.group(2)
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

        # Handle plain text (fallback)
        text_content = convert_paragraph_with_links(part)
        if text_content and isinstance(text_content, str) and len(text_content) > 10:
            sections.append({"type": "paragraph", "content": text_content})
        elif isinstance(text_content, list):
            sections.append({"type": "paragraph", "content": text_content})

    return sections


def search_asset_by_filename(filename):
    """Search for existing asset by filename"""
    print(f"Searching for asset with filename: {filename}")
    search_url = f"{BASE_URL}/assets?fields.file.fileName={urllib_quote(filename)}&locale=en-US"
    result = make_request(search_url)

    if result and result.get("items"):
        print(f"Found existing asset: {filename}")
        return result["items"][0]
    else:
        print(f"No existing asset found for: {filename}")
        return None


def upload_image_asset(image_url, alt_text=""):
    """Upload an image from URL to Contentful as an asset"""

    if not image_url:
        return None

    print(f"Uploading image: {image_url}")

    try:
        # Download the image first
        image_req = request.Request(image_url)
        image_req.add_header(
            "User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )

        context = create_ssl_context()
        image_response = request.urlopen(image_req, context=context)

        content_type = image_response.info().get("content-type", "image/jpeg")

        # Extract filename from URL
        filename = os.path.basename(image_url.split("?")[0])
        if not filename or "." not in filename:
            guessed_ext = mimetypes.guess_extension(content_type)
            if guessed_ext:
                filename = "image" + guessed_ext
            else:
                filename = "image.jpg"

        # Check if asset already exists
        existing_asset = search_asset_by_filename(filename)
        if existing_asset:
            asset_id = existing_asset.get("sys", {}).get("id")
            if asset_id:
                print(f"Reusing existing asset: {asset_id}")
                return asset_id

        # 1. Create asset entry
        asset_data = {
            "fields": {
                "title": {"en-US": alt_text if alt_text else filename},
                "description": {"en-US": alt_text if alt_text else ""},
                "file": {
                    "en-US": {
                        "contentType": content_type,
                        "fileName": filename,
                        "upload": image_url,  # Use the URL directly for upload
                    }
                },
            }
        }

        asset_url = f"{BASE_URL}/assets"
        asset_response = make_request(
            asset_url, method="POST", data=asset_data
        )

        if not asset_response:
            print("Failed to create asset")
            return None

        asset_id = asset_response.get("sys", {}).get("id")
        print(f"Asset created successfully: {asset_id}")

        if not asset_id:
            print(f"Could not get asset ID from response: {asset_response}")
            return None

        # 2. Process the asset
        print(f"Processing asset: {asset_id}")
        process_url = f"{BASE_URL}/assets/{asset_id}/files/en-US/process"
        asset_version = asset_response.get("sys", {}).get("version", 1)

        process_headers = {
            "Authorization": "Bearer " + CMA_TOKEN,
            "X-Contentful-Version": str(asset_version),
        }

        process_req = request.Request(
            process_url,
            data="".encode("utf-8"),
            headers=process_headers,
            method="PUT"
        )

        try:
            context = create_ssl_context()
            request.urlopen(process_req, context=context)
            print(f"Successfully uploaded and processed asset: {asset_id}")
            return asset_id

        except error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            print(
                f"HTTP Error processing asset {asset_id}: {e.code} - {e.reason}")
            print(f"Error body: {error_body}")
            return asset_id

        except Exception as e:
            print(f"Error processing asset: {e}")
            return asset_id

    except Exception as e:
        print(f"Error uploading image {image_url}: {e}")
        return None


def convert_body_to_rich_text(body_array):
    """Convert the body array to Contentful Rich Text format"""
    if not body_array:
        return {"nodeType": "document", "data": {}, "content": []}

    content = []

    def create_text_node(value, is_hyperlink=False, url=None):
        """Helper to create a text or hyperlink node."""
        # Decode HTML entities like &nbsp; &amp; etc.
        decoded_value = html.unescape(
            value) if isinstance(value, str) else value
        text_node = {
            "nodeType": "text",
            "value": decoded_value,
            "marks": [],
            "data": {},
        }

        if is_hyperlink:
            if "https://www.point.me/c/insights/" in url:
                url = url.replace(
                    "https://www.point.me/c/insights/", "/insights/")

            return {
                "nodeType": "hyperlink",
                "data": {"uri": url},
                "content": [text_node]
            }

        return text_node

    for item in body_array:
        item_type = item.get("type", "")

        if item_type == "paragraph" or item_type == "heading":
            is_heading = item_type == "heading"
            paragraph_content = item.get("content", "")

            if is_heading:
                level = item.get("level", 1)
                rich_node_type = f"heading-{level}"
            else:
                rich_node_type = "paragraph"

            if isinstance(paragraph_content, list):
                nodes = []
                for inline_item in paragraph_content:
                    if inline_item.get("type") == "text":
                        nodes.append(create_text_node(
                            inline_item.get("text", "")))
                    elif inline_item.get("type") == "hyperlink":
                        nodes.append(
                            create_text_node(
                                inline_item.get("text", ""),
                                is_hyperlink=True,
                                url=inline_item.get("url", "")
                            )
                        )

                content.append({
                    "nodeType": rich_node_type,
                    "data": {},
                    "content": nodes,
                })
            else:
                content.append({
                    "nodeType": rich_node_type,
                    "data": {},
                    "content": [create_text_node(paragraph_content)],
                })

        elif item_type == "image":
            alt_text = item.get("alt", "")
            src = item.get("src", "")

            asset_id = upload_image_asset(src, alt_text)

            if asset_id:
                content.append({
                    "nodeType": "embedded-asset-block",
                    "data": {
                        "target": {
                            "sys": {
                                "type": "Link",
                                "linkType": "Asset",
                                "id": asset_id,
                            }
                        }
                    },
                    "content": [],
                })
            else:
                content.append({
                    "nodeType": "paragraph",
                    "data": {},
                    "content": [
                        create_text_node(
                            f"[Image could not be uploaded: {alt_text} - {src}]")
                    ],
                })

        elif item_type == "list":
            list_type = "ordered-list" if item.get(
                "ordered", False) else "unordered-list"
            list_items = []

            for list_item in item.get("items", []):
                list_item_nodes = []

                if isinstance(list_item, list):
                    for inline_item in list_item:
                        if inline_item.get("type") == "text":
                            list_item_nodes.append(
                                create_text_node(inline_item.get("text", "")))
                        elif inline_item.get("type") == "hyperlink":
                            list_item_nodes.append(
                                create_text_node(
                                    inline_item.get("text", ""),
                                    is_hyperlink=True,
                                    url=inline_item.get("url", "")
                                )
                            )
                else:
                    item_text = list_item.get("content", "") if isinstance(
                        list_item, dict) else list_item
                    list_item_nodes.append(create_text_node(item_text))

                list_items.append({
                    "nodeType": "list-item",
                    "data": {},
                    "content": [
                        {"nodeType": "paragraph", "data": {},
                            "content": list_item_nodes}
                    ],
                })

            content.append(
                {"nodeType": list_type, "data": {}, "content": list_items})

        elif item_type == "table":
            # Convert table to Contentful Rich Text table format
            table_rows = []
            rows_data = item.get("rows", [])

            for row in rows_data:
                table_cells = []
                # Check if this row is marked as a header row
                if isinstance(row, dict):
                    is_header_row = row.get("isHeader", False)
                    cells = row.get("cells", [])
                else:
                    # Legacy format: just a list of cells
                    is_header_row = False
                    cells = row

                for cell_data in cells:
                    # Create cell content nodes
                    cell_content_nodes = []

                    if isinstance(cell_data, list):
                        # Cell contains inline content (text/links)
                        for inline_item in cell_data:
                            if inline_item.get("type") == "text":
                                cell_content_nodes.append(
                                    create_text_node(inline_item.get("text", "")))
                            elif inline_item.get("type") == "hyperlink":
                                cell_content_nodes.append(
                                    create_text_node(
                                        inline_item.get("text", ""),
                                        is_hyperlink=True,
                                        url=inline_item.get("url", "")
                                    )
                                )
                    elif isinstance(cell_data, str):
                        # Simple text cell
                        cell_content_nodes.append(create_text_node(cell_data))

                    # Wrap cell content in a paragraph
                    cell_paragraph = {
                        "nodeType": "paragraph",
                        "data": {},
                        "content": cell_content_nodes if cell_content_nodes else [create_text_node("")]
                    }

                    # Create table cell
                    cell_node_type = "table-header-cell" if is_header_row else "table-cell"
                    table_cells.append({
                        "nodeType": cell_node_type,
                        "data": {},
                        "content": [cell_paragraph]
                    })

                # Create table row
                if table_cells:
                    table_rows.append({
                        "nodeType": "table-row",
                        "data": {},
                        "content": table_cells
                    })

            # Add table to content
            if table_rows:
                content.append({
                    "nodeType": "table",
                    "data": {},
                    "content": table_rows
                })

    return {"nodeType": "document", "data": {}, "content": content}


def create_slug(title):
    """Create a URL-friendly slug from a title"""
    slug = (
        title.lower()
        .replace(" ", "-")
        .replace("?", "").replace("!", "").replace(",", "").replace(".", "")
        .replace("'", "").replace('"', "").replace(":", "").replace(";", "")
        .replace("(", "").replace(")", "").replace("&", "and").replace("$", "")
        .replace("%", "")
    )
    slug = "".join(c for c in slug if c.isalnum() or c == "-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    slug = slug.strip("-")
    return slug[:100]


def search_person_by_name(full_name):
    """Search for existing person entry by name"""
    print(f"Searching for person: {full_name}")
    search_url = f"{BASE_URL}/entries?content_type=person&fields.name[match]={urllib_quote(full_name)}"
    result = make_request(search_url)

    if result and result.get("items"):
        print(f"Found existing person: {full_name}")
        return result["items"][0]
    else:
        print(f"No existing person found for: {full_name}")
        return None


def create_person_entry(author_info):
    """Create a new person entry in Contentful"""
    full_name = author_info.get("full_name", "Unknown")
    person_slug = create_slug(full_name)

    print(f"Creating new person: {full_name}")

    person_data = {
        "fields": {
            "name": {"en-US": full_name},
            "slug": {"en-US": person_slug},
            "jobTitle": {"en-US": "Point.Me"},
            "indexed": {"en-US": True},
            "hidden": {"en-US": False},
        }
    }

    email = author_info.get("email", "").strip()
    if email:
        person_data["fields"]["emailAddress"] = {"en-US": email}

    url = f"{BASE_URL}/entries"
    headers = {"X-Contentful-Content-Type": "person"}
    response = make_request(
        url, method="POST", data=person_data, headers=headers)

    if response:
        person_id = response.get("sys", {}).get("id")
        print(f"Successfully created person: {person_id}")
        return response
    else:
        print(f"Failed to create person: {full_name}")
        return None


def get_or_create_person(author_info):
    """Get existing person or create a new one"""
    if not author_info or not author_info.get("full_name", "").strip():
        return None

    full_name = author_info.get("full_name").strip()

    existing_person = search_person_by_name(full_name)
    if existing_person:
        return existing_person

    return create_person_entry(author_info)


def search_tag_by_name(tag_name):
    """Search for existing tag entry by name"""
    print(f"Searching for tag: {tag_name}")
    search_url = f"{BASE_URL}/entries?content_type=tag&fields.name[match]={urllib_quote(tag_name)}"
    result = make_request(search_url)

    if result and result.get("items"):
        print(f"Found existing tag: {tag_name}")
        return result["items"][0]
    else:
        print(f"No existing tag found for: {tag_name}")
        return None


def create_tag_entry(category_name, featured_image_asset_id):
    """Create a new tag entry in Contentful"""
    print(f"Creating new tag: {category_name}")

    tag_slug = create_slug(category_name)
    cms_label = f"{category_name} tag"
    description = f"{category_name} related articles"

    tag_data = {
        "fields": {
            "cmsLabel": {"en-US": cms_label},
            "name": {"en-US": category_name},
            "tagType": {
                "en-US": {
                    "sys": {
                        "type": "Link",
                        "linkType": "Entry",
                        "id": "vAweVbOxp80avHmjvV6sY",  # Hardcoded ID
                    }
                }
            },
            "slug": {"en-US": tag_slug},
            "description": {"en-US": description},
            "indexed": {"en-US": True},
            "hidden": {"en-US": False},
        }
    }

    if featured_image_asset_id:
        tag_data["fields"]["featuredImage"] = {
            "en-US": {
                "sys": {
                    "type": "Link",
                    "linkType": "Asset",
                    "id": featured_image_asset_id,
                }
            }
        }

    url = f"{BASE_URL}/entries"
    headers = {"X-Contentful-Content-Type": "tag"}
    response = make_request(url, method="POST", data=tag_data, headers=headers)

    if response:
        tag_id = response.get("sys", {}).get("id")
        print(f"Successfully created tag: {tag_id}")
        return response
    else:
        print(f"Failed to create tag: {category_name}")
        return None


def get_or_create_tag(category_name, featured_image_asset_id):
    """Get existing tag or create a new one"""
    if not category_name or not category_name.strip():
        return None

    category_name = category_name.strip()

    existing_tag = search_tag_by_name(category_name)
    if existing_tag:
        return existing_tag

    return create_tag_entry(category_name, featured_image_asset_id)


def search_component_by_label(cms_label):
    """Search for existing component entry by cmsLabel"""
    print(f"Searching for component: {cms_label}")
    search_url = f"{BASE_URL}/entries?content_type={CONTENT_TYPE_ID}&fields.cmsLabel[match]={urllib_quote(cms_label)}"
    result = make_request(search_url)

    if result and result.get("items"):
        print(f"Found existing component: {cms_label}")
        return result["items"][0]
    else:
        print(f"No existing component found for: {cms_label}")
        return None


def create_component_entry(post_data):
    """Create a component entry in Contentful"""

    heading = post_data.get("heading", "Untitled")
    cms_label = post_data.get("cmsLabel", heading)

    # Check if component already exists
    existing_component = search_component_by_label(cms_label)
    if existing_component:
        component_id = existing_component.get("sys", {}).get("id")
        if component_id:
            print(f"Reusing existing component: {component_id}")
            return existing_component

    rich_text_body = convert_body_to_rich_text(post_data.get("body", []))

    entry_data = {
        "fields": {
            "cmsLabel": {"en-US": cms_label},
            "componentType": {"en-US": "Rich text"},
            "heading": {"en-US": heading},
            "body": {"en-US": rich_text_body},
            "showHeading": {"en-US": False},
        }
    }

    url = f"{BASE_URL}/entries"
    headers = {"X-Contentful-Content-Type": CONTENT_TYPE_ID}

    print(f"Creating component: {heading}")
    response = make_request(
        url, method="POST", data=entry_data, headers=headers)

    if response:
        component_id = response.get("sys", {}).get("id")
        print(f"Successfully created component: {component_id}")
        return response
    else:
        print(f"Failed to create component: {heading}")
        return None


def search_article_by_label(cms_label):
    """Search for existing article entry by cmsLabel"""
    print(f"Searching for article: {cms_label}")
    search_url = f"{BASE_URL}/entries?content_type=article&fields.cmsLabel[match]={urllib_quote(cms_label)}"
    result = make_request(search_url)

    if result and result.get("items"):
        print(f"Found existing article: {cms_label}")
        return result["items"][0]
    else:
        print(f"No existing article found for: {cms_label}")
        return None


def create_article_entry(component_response, post_data, background_colour=None):
    """Create an article entry that references the Rich text component"""

    if not component_response:
        return False

    component_id = component_response.get("sys", {}).get("id")
    if not component_id:
        print("Could not get component ID from response")
        return False

    article_title = post_data.get("heading", "Untitled")

    # Check if article already exists
    existing_article = search_article_by_label(article_title)
    if existing_article:
        article_id = existing_article.get("sys", {}).get("id")
        if article_id:
            print(f"Article already exists: {article_id}. Skipping creation.")
            return True

    # Use existing slug from post_data if available, otherwise generate one
    article_slug = post_data.get("slug")
    if article_slug:
        print(f"Using existing slug from WordPress: {article_slug}")
    else:
        article_slug = create_slug(article_title)
        print(f"Generated new slug: {article_slug}")

    article_data = {
        "fields": {
            "articleType": {
                "en-US": {
                    "sys": {
                        "type": "Link",
                        "linkType": "Entry",
                        "id": "68Vun3nbgcEEaDgnatAsi9",  # Hardcoded ID
                    }
                }
            },
            "cmsLabel": {"en-US": article_title},
            "title": {"en-US": article_title},
            "slug": {"en-US": article_slug},
            "content": {
                "en-US": [
                    {"sys": {"type": "Link", "linkType": "Entry", "id": component_id}}
                ]
            },
        }
    }

    # Add background colour
    if background_colour:
        article_data["fields"]["backgroundColour"] = {
            "en-US": background_colour}
        print(f"Assigning background colour: {background_colour}")

    # Add publication date
    publication_date = post_data.get("publicationDate")
    if publication_date:
        print(f"Adding publication date to article: {publication_date}")
        article_data["fields"]["date"] = {"en-US": publication_date}

    # --- Author and Image Handling ---

    # Featured Image
    featured_image_url = post_data.get("featuredImage")
    featured_image_asset_id = None
    if featured_image_url:
        print(f"Uploading featured image: {featured_image_url}")
        featured_image_asset_id = upload_image_asset(
            featured_image_url, f"Featured image for {article_title}"
        )
        if featured_image_asset_id:
            article_data["fields"]["featuredImage"] = {
                "en-US": {"sys": {"type": "Link", "linkType": "Asset", "id": featured_image_asset_id}}
            }

    # Author
    author_info = post_data.get("author")
    if author_info:
        person_response = get_or_create_person(author_info)
        if person_response and person_response.get("sys", {}).get("id"):
            person_id = person_response["sys"]["id"]
            print(
                f"Adding author to article: {author_info.get('full_name', 'Unknown')}")
            article_data["fields"]["author"] = {
                "en-US": {"sys": {"type": "Link", "linkType": "Entry", "id": person_id}}
            }

    # Tags (Categories)
    categories = post_data.get("categories", [])
    if categories:
        tag_links = []
        for category in categories:
            tag_response = get_or_create_tag(category, featured_image_asset_id)
            if tag_response and tag_response.get("sys", {}).get("id"):
                tag_id = tag_response["sys"]["id"]
                tag_links.append(
                    {"sys": {"type": "Link", "linkType": "Entry", "id": tag_id}}
                )

        if tag_links:
            article_data["fields"]["tags"] = {"en-US": tag_links}
            print(f"Added {len(tag_links)} tags to article")

    # Create the article entry
    url = f"{BASE_URL}/entries"
    headers = {"X-Contentful-Content-Type": "article"}

    print(f"Creating article: {article_title}")

    response = make_request(
        url, method="POST", data=article_data, headers=headers)

    if response:
        article_id = response.get("sys", {}).get("id")
        print(f"Successfully created article: {article_id}")
        return True
    else:
        print(f"Failed to create article: {article_title}")
        return False


def create_entry(post_data, background_colour=None):
    """Create component and article entries"""
    component_response = create_component_entry(post_data)
    if component_response:
        return create_article_entry(component_response, post_data, background_colour)
    return False


def main():
    """Main function to process the JSON file and upload entries"""

    # Parse command-line arguments
    parser = argparse.ArgumentParser(
        description='Upload blog posts from JSON file to Contentful')
    parser.add_argument(
        'json_file', help='Path to the JSON file with blog posts')
    parser.add_argument('-start', type=int, default=1,
                        help='Starting article index (1-based, default: 1)')
    parser.add_argument('-test', type=int, default=None,
                        help='Number of articles to process from start (default: all)')

    args = parser.parse_args()
    json_file = args.json_file

    try:
        with open(json_file, "r", encoding="utf-8") as f:
            posts = json.load(f)

        print(f"Loaded {len(posts)} posts from {json_file}")

        # Background colours to cycle through
        BACKGROUND_COLOURS = ["Yellow", "Teal", "Orange", "Blue"]

        # Process article range based on command-line arguments
        start_article = args.start  # First article to process (1-based)

        # Calculate end_article based on -test flag
        if args.test is not None:
            # Last article to process (1-based, inclusive)
            end_article = start_article + args.test
            print(
                f"TESTING MODE: Processing {args.test} articles starting from {start_article} (articles {start_article} to {end_article - 1})")
            posts_to_process = posts[start_article - 1: end_article - 1]
        else:
            end_article = -1  # Process all articles from start_article onwards
            print(
                f"Processing all articles from {start_article} onwards ({len(posts) - start_article + 1} articles)")
            posts_to_process = posts[start_article - 1:]

        success_count = 0
        total_count = len(posts_to_process)

        for i, post in enumerate(posts_to_process, 1):
            heading = post.get("heading", "Untitled")

            print(f"\nProcessing post {i}/{total_count}: {heading}")

            # Calculate background colour based on original article index
            # 0-based index in full posts array
            article_index = start_article - 1 + (i - 1)
            background_colour = BACKGROUND_COLOURS[article_index % len(
                BACKGROUND_COLOURS)]

            if create_entry(post, background_colour):
                success_count += 1

            # Add a small delay to avoid rate limiting
            time.sleep(1)

        print("\n" + "=" * 50)
        print("Upload completed!")
        print(f"Successfully uploaded: {success_count}/{total_count}")

    except IOError as e:
        print(f"Error reading file {json_file}: {e}", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        print(f"Error parsing JSON: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
