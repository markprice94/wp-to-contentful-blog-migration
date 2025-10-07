#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Contentful Management API Uploader for Python 2.7
Uploads blog posts from JSON file to Contentful space
"""

import json
import urllib2
import ssl
import sys
import time
import codecs
import mimetypes
import os
from datetime import datetime

try:
    from urllib import quote as urllib_quote
except ImportError:
    from urllib.parse import quote as urllib_quote

# Contentful Configuration
SPACE_ID = "alwdzgjlz5qv"
ENVIRONMENT = "marketing-blog-test"
CMA_TOKEN = "CFPAT-LpdbClVOJQasRAQUHMDoDYJ1MWpS8qEgwZzJpEWc7m0"
CONTENT_TYPE_ID = "component"

# Base URL for Contentful Management API
BASE_URL = (
    "https://api.contentful.com/spaces/{space_id}/environments/{environment}".format(
        space_id=SPACE_ID, environment=ENVIRONMENT
    )
)


def create_ssl_context():
    """Create SSL context for Python 2.7 compatibility"""
    try:
        # For Python 2.7.9+
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        return context
    except AttributeError:
        # For older Python 2.7 versions
        return None


def make_request(url, method="GET", data=None, headers=None):
    """Make HTTP request with proper error handling"""
    if headers is None:
        headers = {}

    # Add required headers
    headers["Authorization"] = "Bearer " + CMA_TOKEN
    headers["Content-Type"] = "application/vnd.contentful.management.v1+json"

    # Create request
    if data:
        data = json.dumps(data)
        if isinstance(data, unicode):
            data = data.encode("utf-8")

    req = urllib2.Request(url, data=data, headers=headers)
    req.get_method = lambda: method

    try:
        # Create SSL context
        context = create_ssl_context()
        if context:
            response = urllib2.urlopen(req, context=context)
        else:
            response = urllib2.urlopen(req)

        response_data = response.read()
        return json.loads(response_data)

    except urllib2.HTTPError as e:
        error_body = e.read()
        print("HTTP Error {}: {}".format(e.code, e.reason))
        print("Error body: {}".format(error_body))

        # Handle specific error cases
        if e.code == 409:
            print(
                "Entry with this ID already exists. Try running the script again to create with a new timestamp."
            )
        elif e.code == 422:
            print("Validation error - check the data format and field types.")
        elif e.code == 401:
            print("Authentication failed - check your CMA token.")
        elif e.code == 404:
            print(
                "Space or environment not found - check your space ID and environment."
            )

        return None
    except Exception as e:
        print("Request failed: {}".format(str(e)))
        return None


def upload_image_asset(image_url, alt_text=""):
    """Upload an image from URL to Contentful as an asset"""

    if not image_url:
        return None

    print("Uploading image: {}".format(image_url))

    try:
        # Download the image first
        image_req = urllib2.Request(image_url)
        image_req.add_header(
            "User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )

        context = create_ssl_context()
        if context:
            image_response = urllib2.urlopen(image_req, context=context)
        else:
            image_response = urllib2.urlopen(image_req)

        image_data = image_response.read()
        content_type = image_response.headers.get("content-type", "image/jpeg")

        # Extract filename from URL
        filename = os.path.basename(image_url.split("?")[0])
        if not filename or "." not in filename:
            # Guess extension from content type
            if "jpeg" in content_type or "jpg" in content_type:
                filename = "image.jpg"
            elif "png" in content_type:
                filename = "image.png"
            elif "gif" in content_type:
                filename = "image.gif"
            else:
                filename = "image.jpg"

        # Create the asset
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

        # Create asset entry
        asset_url = "{}/assets".format(BASE_URL)
        headers = {
            "Authorization": "Bearer " + CMA_TOKEN,
            "Content-Type": "application/vnd.contentful.management.v1+json",
        }

        asset_response = make_request(
            asset_url, method="POST", data=asset_data, headers=headers
        )

        if not asset_response:
            print("Failed to create asset")
            return None

        print(
            "Asset created successfully: {}".format(
                asset_response.get("sys", {}).get("id", "unknown")
            )
        )
        asset_id = asset_response.get("sys", {}).get("id")
        if not asset_id:
            print("Could not get asset ID from response: {}".format(asset_response))
            return None

        # Process the asset (this makes it available)
        print("Processing asset: {}".format(asset_id))
        process_url = "{}/assets/{}/files/en-US/process".format(BASE_URL, asset_id)
        process_headers = {
            "Authorization": "Bearer " + CMA_TOKEN,
            "X-Contentful-Version": str(
                asset_response.get("sys", {}).get("version", 1)
            ),
        }

        # Make a direct HTTP request for processing since it might not return JSON
        try:
            req = urllib2.Request(process_url, data="", headers=process_headers)
            req.get_method = lambda: "PUT"

            context = create_ssl_context()
            if context:
                response = urllib2.urlopen(req, context=context)
            else:
                response = urllib2.urlopen(req)

            response_code = response.getcode()
            response_data = response.read()

            if response_code in [200, 204]:  # Success codes
                print("Successfully uploaded and processed asset: {}".format(asset_id))
                return asset_id
            else:
                print(
                    "Asset processing returned code {}: {}".format(
                        response_code, response_data
                    )
                )
                return asset_id  # Return asset_id anyway, it might still work

        except urllib2.HTTPError as e:
            error_body = e.read()
            print(
                "HTTP Error processing asset {}: {} - {}".format(
                    e.code, e.reason, error_body
                )
            )
            # Asset might still be usable even if processing "failed"
            return asset_id
        except Exception as e:
            print("Error processing asset: {}".format(str(e)))
            # Asset might still be usable even if processing "failed"
            return asset_id

    except Exception as e:
        print("Error uploading image {}: {}".format(image_url, str(e)))
        return None


def convert_body_to_rich_text(body_array):
    """Convert the body array to Contentful Rich Text format"""
    if not body_array:
        return {"nodeType": "document", "data": {}, "content": []}

    content = []

    for item in body_array:
        item_type = item.get("type", "")

        if item_type == "paragraph":
            paragraph_content = item.get("content", "")

            # Handle inline content with links
            if isinstance(paragraph_content, list):
                # New format with inline content (text + hyperlinks)
                paragraph_nodes = []
                for inline_item in paragraph_content:
                    if inline_item.get("type") == "text":
                        paragraph_nodes.append(
                            {
                                "nodeType": "text",
                                "value": inline_item.get("text", ""),
                                "marks": [],
                                "data": {},
                            }
                        )
                    elif inline_item.get("type") == "hyperlink":
                        # Get the original URL
                        url = inline_item.get("url", "")
                        # Convert absolute Point.me URLs to relative
                        if "https://www.point.me/c/insights/" in url:
                            url = url.replace("https://www.point.me/c/insights/", "/insights/")
                        
                        paragraph_nodes.append(
                            {
                                "nodeType": "hyperlink",
                                "data": {"uri": url},
                                "content": [
                                    {
                                        "nodeType": "text",
                                        "value": inline_item.get("text", ""),
                                        "marks": [],
                                        "data": {},
                                    }
                                ],
                            }
                        )

                content.append(
                    {
                        "nodeType": "paragraph",
                        "data": {},
                        "content": paragraph_nodes,
                    }
                )
            else:
                # Legacy format with simple text
                content.append(
                    {
                        "nodeType": "paragraph",
                        "data": {},
                        "content": [
                            {
                                "nodeType": "text",
                                "value": paragraph_content,
                                "marks": [],
                                "data": {},
                            }
                        ],
                    }
                )

        elif item_type == "heading":
            level = item.get("level", 1)
            heading_type = "heading-{}".format(level)
            heading_content = item.get("content", "")

            # Handle inline content with links in headings
            if isinstance(heading_content, list):
                # New format with inline content (text + hyperlinks)
                heading_nodes = []
                for inline_item in heading_content:
                    if inline_item.get("type") == "text":
                        heading_nodes.append(
                            {
                                "nodeType": "text",
                                "value": inline_item.get("text", ""),
                                "marks": [],
                                "data": {},
                            }
                        )
                    elif inline_item.get("type") == "hyperlink":
                        # Get the original URL
                        url = inline_item.get("url", "")
                        # Convert absolute Point.me URLs to relative
                        if "https://www.point.me/c/insights/" in url:
                            url = url.replace("https://www.point.me/c/insights/", "/insights/")
                        
                        heading_nodes.append(
                            {
                                "nodeType": "hyperlink",
                                "data": {"uri": url},
                                "content": [
                                    {
                                        "nodeType": "text",
                                        "value": inline_item.get("text", ""),
                                        "marks": [],
                                        "data": {},
                                    }
                                ],
                            }
                        )

                content.append(
                    {
                        "nodeType": heading_type,
                        "data": {},
                        "content": heading_nodes,
                    }
                )
            else:
                # Legacy format with simple text
                content.append(
                    {
                        "nodeType": heading_type,
                        "data": {},
                        "content": [
                            {
                                "nodeType": "text",
                                "value": heading_content,
                                "marks": [],
                                "data": {},
                            }
                        ],
                    }
                )

        elif item_type == "image":
            # Upload image and embed it in Rich Text
            alt_text = item.get("alt", "")
            src = item.get("src", "")

            # Upload the image as an asset
            asset_id = upload_image_asset(src, alt_text)

            if asset_id:
                # Embed the asset in Rich Text format
                content.append(
                    {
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
                    }
                )
            else:
                # Fallback to text if upload fails
                content.append(
                    {
                        "nodeType": "paragraph",
                        "data": {},
                        "content": [
                            {
                                "nodeType": "text",
                                "value": "[Image could not be uploaded: {} - {}]".format(
                                    alt_text, src
                                ),
                                "marks": [],
                                "data": {},
                            }
                        ],
                    }
                )

        elif item_type == "list":
            # Handle lists
            list_type = (
                "ordered-list" if item.get("ordered", False) else "unordered-list"
            )
            list_items = []

            for list_item in item.get("items", []):
                # Handle different formats of list items
                if isinstance(list_item, list):
                    # New format with inline content (text + hyperlinks)
                    list_item_nodes = []
                    for inline_item in list_item:
                        if inline_item.get("type") == "text":
                            list_item_nodes.append(
                                {
                                    "nodeType": "text",
                                    "value": inline_item.get("text", ""),
                                    "marks": [],
                                    "data": {},
                                }
                            )
                        elif inline_item.get("type") == "hyperlink":
                            # Get the original URL
                            url = inline_item.get("url", "")
                            # Convert absolute Point.me URLs to relative
                            if "https://www.point.me/c/insights/" in url:
                                url = url.replace("https://www.point.me/c/insights/", "/insights/")
                            
                            list_item_nodes.append(
                                {
                                    "nodeType": "hyperlink",
                                    "data": {"uri": url},
                                    "content": [
                                        {
                                            "nodeType": "text",
                                            "value": inline_item.get("text", ""),
                                            "marks": [],
                                            "data": {},
                                        }
                                    ],
                                }
                            )

                    list_items.append(
                        {
                            "nodeType": "list-item",
                            "data": {},
                            "content": [
                                {
                                    "nodeType": "paragraph",
                                    "data": {},
                                    "content": list_item_nodes,
                                }
                            ],
                        }
                    )
                else:
                    # Legacy format (string or dict)
                    if isinstance(list_item, dict):
                        item_text = list_item.get("content", "")
                    else:
                        item_text = list_item

                    list_items.append(
                        {
                            "nodeType": "list-item",
                            "data": {},
                            "content": [
                                {
                                    "nodeType": "paragraph",
                                    "data": {},
                                    "content": [
                                        {
                                            "nodeType": "text",
                                            "value": item_text,
                                            "marks": [],
                                            "data": {},
                                        }
                                    ],
                                }
                            ],
                        }
                    )

            content.append({"nodeType": list_type, "data": {}, "content": list_items})

    return {"nodeType": "document", "data": {}, "content": content}


def create_slug(title):
    """Create a URL-friendly slug from a title"""
    slug = (
        title.lower()
        .replace(" ", "-")
        .replace("?", "")
        .replace("!", "")
        .replace(",", "")
        .replace(".", "")
        .replace("'", "")
        .replace('"', "")
        .replace(":", "")
        .replace(";", "")
        .replace("(", "")
        .replace(")", "")
        .replace("&", "and")
        .replace("$", "")
        .replace("%", "")
    )
    # Remove any remaining special characters and multiple dashes
    slug = "".join(c for c in slug if c.isalnum() or c == "-")
    # Remove multiple consecutive dashes
    while "--" in slug:
        slug = slug.replace("--", "-")
    # Remove leading/trailing dashes
    slug = slug.strip("-")
    return slug[:100]  # Limit length


def search_person_by_name(full_name):
    """Search for existing person entry by name"""
    print("Searching for person: {}".format(full_name))

    # Search entries by content type and name field
    search_url = "{}/entries?content_type=person&fields.name[match]={}".format(
        BASE_URL, urllib_quote(full_name.encode("utf-8"))
    )

    headers = {
        "Authorization": "Bearer " + CMA_TOKEN,
        "Content-Type": "application/vnd.contentful.management.v1+json",
    }

    try:
        req = urllib2.Request(search_url, headers=headers)
        context = create_ssl_context()
        if context:
            response = urllib2.urlopen(req, context=context)
        else:
            response = urllib2.urlopen(req)

        response_data = response.read()
        result = json.loads(response_data)

        if result.get("items"):
            print("Found existing person: {}".format(full_name))
            return result["items"][0]  # Return first match
        else:
            print("No existing person found for: {}".format(full_name))
            return None

    except urllib2.HTTPError as e:
        error_body = e.read()
        print(
            "Error searching for person {}: {} - {}".format(
                full_name, e.code, error_body
            )
        )
        return None
    except Exception as e:
        print("Error searching for person {}: {}".format(full_name, str(e)))
        return None


def create_person_entry(author_info):
    """Create a new person entry in Contentful"""
    full_name = author_info.get("full_name", "Unknown")
    person_slug = create_slug(full_name)

    # Generate person entry ID
    import datetime

    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    person_entry_id = "person-{}-{}".format(person_slug[:30], timestamp)

    print("Creating new person: {}".format(full_name))

    # Prepare person entry data
    person_data = {
        "fields": {
            "name": {"en-US": full_name},
            "slug": {"en-US": person_slug},
            "jobTitle": {"en-US": "Point.Me"},
            "indexed": {"en-US": True},
            "hidden": {"en-US": False},
        }
    }

    # Add email if available
    email = author_info.get("email", "").strip()
    if email:
        person_data["fields"]["emailAddress"] = {"en-US": email}

    # Create the person entry
    url = "{}/entries/{}".format(BASE_URL, person_entry_id)

    headers = {
        "Authorization": "Bearer " + CMA_TOKEN,
        "Content-Type": "application/vnd.contentful.management.v1+json",
        "X-Contentful-Content-Type": "person",
    }

    response = make_request(url, method="PUT", data=person_data, headers=headers)

    if response:
        print("Successfully created person: {}".format(person_entry_id))
        return response
    else:
        print("Failed to create person: {}".format(full_name))
        return None


def get_or_create_person(author_info):
    """Get existing person or create a new one"""
    if not author_info:
        return None

    full_name = author_info.get("full_name", "").strip()
    if not full_name:
        return None

    # First, search for existing person
    existing_person = search_person_by_name(full_name)
    if existing_person:
        return existing_person

    # If not found, create new person
    return create_person_entry(author_info)


def search_tag_by_name(tag_name):
    """Search for existing tag entry by name"""
    print("Searching for tag: {}".format(tag_name))

    # Search entries by content type and name field
    search_url = "{}/entries?content_type=tag&fields.name[match]={}".format(
        BASE_URL, urllib_quote(tag_name.encode("utf-8"))
    )

    headers = {
        "Authorization": "Bearer " + CMA_TOKEN,
        "Content-Type": "application/vnd.contentful.management.v1+json",
    }

    try:
        req = urllib2.Request(search_url, headers=headers)
        context = create_ssl_context()
        if context:
            response = urllib2.urlopen(req, context=context)
        else:
            response = urllib2.urlopen(req)

        response_data = response.read()
        result = json.loads(response_data)

        if result.get("items"):
            print("Found existing tag: {}".format(tag_name))
            return result["items"][0]  # Return first match
        else:
            print("No existing tag found for: {}".format(tag_name))
            return None

    except urllib2.HTTPError as e:
        error_body = e.read()
        print(
            "Error searching for tag {}: {} - {}".format(tag_name, e.code, error_body)
        )
        return None
    except Exception as e:
        print("Error searching for tag {}: {}".format(tag_name, str(e)))
        return None


def create_tag_entry(category_name, featured_image_asset_id):
    """Create a new tag entry in Contentful"""
    print("Creating new tag: {}".format(category_name))

    # Generate tag fields
    tag_slug = create_slug(category_name)
    cms_label = "{} tag".format(category_name)
    description = "{} related articles".format(category_name)

    # Generate tag entry ID
    import datetime

    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    tag_entry_id = "tag-{}-{}".format(tag_slug[:30], timestamp)

    # Prepare tag entry data
    tag_data = {
        "fields": {
            "cmsLabel": {"en-US": cms_label},
            "name": {"en-US": category_name},
            "tagType": {
                "en-US": {
                    "sys": {
                        "type": "Link",
                        "linkType": "Entry",
                        "id": "vAweVbOxp80avHmjvV6sY",
                    }
                }
            },
            "slug": {"en-US": tag_slug},
            "description": {"en-US": description},
            "indexed": {"en-US": True},
            "hidden": {"en-US": False},
        }
    }

    # Add featured image if available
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

    # Create the tag entry
    url = "{}/entries/{}".format(BASE_URL, tag_entry_id)

    headers = {
        "Authorization": "Bearer " + CMA_TOKEN,
        "Content-Type": "application/vnd.contentful.management.v1+json",
        "X-Contentful-Content-Type": "tag",
    }

    response = make_request(url, method="PUT", data=tag_data, headers=headers)

    if response:
        print("Successfully created tag: {}".format(tag_entry_id))
        return response
    else:
        print("Failed to create tag: {}".format(category_name))
        return None


def get_or_create_tag(category_name, featured_image_asset_id):
    """Get existing tag or create a new one"""
    if not category_name:
        return None

    category_name = category_name.strip()
    if not category_name:
        return None

    # First, search for existing tag
    existing_tag = search_tag_by_name(category_name)
    if existing_tag:
        return existing_tag

    # If not found, create new tag
    return create_tag_entry(category_name, featured_image_asset_id)


def create_component_entry(post_data):
    """Create a component entry in Contentful"""

    # Generate a unique entry ID based on the heading
    heading = post_data.get("heading", "Untitled")
    # Create a simple slug from heading
    entry_id = (
        heading.lower()
        .replace(" ", "-")
        .replace("?", "")
        .replace("!", "")
        .replace(",", "")
        .replace(".", "")
        .replace("'", "")
        .replace('"', "")
        .replace(":", "")
        .replace(";", "")
    )
    # Limit length and ensure it's valid
    entry_id = "".join(c for c in entry_id if c.isalnum() or c == "-")[:50]

    # Add timestamp to make it more unique and avoid conflicts
    import datetime

    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    entry_id = "{}-{}".format(entry_id[:30], timestamp)

    # Convert body to rich text format
    rich_text_body = convert_body_to_rich_text(post_data.get("body", []))

    # Prepare entry data - use "Rich text" as componentType
    entry_data = {
        "fields": {
            "cmsLabel": {"en-US": post_data.get("cmsLabel", heading)},
            "componentType": {"en-US": "Rich text"},  # Changed to "Rich text"
            "heading": {"en-US": heading},
            "body": {"en-US": rich_text_body},
            "showHeading": {"en-US": False},
        }
    }

    # Create the entry with proper headers
    url = "{}/entries/{}".format(BASE_URL, entry_id)

    # Add the required content type header
    headers = {
        "Authorization": "Bearer " + CMA_TOKEN,
        "Content-Type": "application/vnd.contentful.management.v1+json",
        "X-Contentful-Content-Type": CONTENT_TYPE_ID,
    }

    # Handle Unicode for printing
    if isinstance(heading, unicode):
        heading_safe = heading.encode("utf-8")
    else:
        heading_safe = heading
    print("Creating component: {}".format(heading_safe))
    response = make_request(url, method="PUT", data=entry_data, headers=headers)

    if response:
        print("Successfully created component: {}".format(entry_id))
        return response  # Return the full response to get the entry ID
    else:
        print("Failed to create component: {}".format(heading))
        return None


def create_collection_entry(component_response, post_data):
    """Create a collection entry that references only the fixed component (not the Rich text component)"""

    # Get the original heading for the collection name
    heading = post_data.get("heading", "Untitled")
    collection_label = "{} Content Collection".format(heading)

    # Generate collection entry ID
    import datetime

    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    # Create a simple slug from heading for the ID
    slug_base = (
        heading.lower()
        .replace(" ", "-")
        .replace("?", "")
        .replace("!", "")
        .replace(",", "")
        .replace(".", "")
        .replace("'", "")
        .replace('"', "")
        .replace(":", "")
        .replace(";", "")
    )
    slug_base = "".join(c for c in slug_base if c.isalnum() or c == "-")[:30]
    collection_entry_id = "collection-{}-{}".format(slug_base, timestamp)

    # Prepare collection entry data - only reference the fixed component, not the Rich text component
    collection_data = {
        "fields": {
            "cmsLabel": {"en-US": collection_label},
            "collectionType": {"en-US": "Blog article"},
            "textSize": {"en-US": "Medium"},
            "showHeading": {"en-US": True},
            "contents": {
                "en-US": [
                    {
                        "sys": {
                            "type": "Link",
                            "linkType": "Entry",
                            "id": "3UsWv18egeI6hk41Keo0D1",
                        }
                    }
                ]
            },
        }
    }

    # Create the collection entry
    url = "{}/entries/{}".format(BASE_URL, collection_entry_id)

    # Add the required content type header for collection
    headers = {
        "Authorization": "Bearer " + CMA_TOKEN,
        "Content-Type": "application/vnd.contentful.management.v1+json",
        "X-Contentful-Content-Type": "collection",
    }

    # Handle Unicode for printing
    if isinstance(collection_label, unicode):
        label_safe = collection_label.encode("utf-8")
    else:
        label_safe = collection_label
    print("Creating collection: {}".format(label_safe))

    response = make_request(url, method="PUT", data=collection_data, headers=headers)

    if response:
        print("Successfully created collection: {}".format(collection_entry_id))
        return response
    else:
        print("Failed to create collection: {}".format(collection_label))
        return None


def create_article_entry(component_response, post_data):
    """Create an article entry that references only the Rich text component"""

    if not component_response:
        return False

    # Get the component ID from the response
    component_id = component_response.get("sys", {}).get("id")
    if not component_id:
        print("Could not get component ID from response")
        return False

    # Use the clean heading for the article title
    article_title = post_data.get("heading", "Untitled")

    # Create slug from title
    slug = create_slug(article_title)

    # Generate article entry ID
    import datetime

    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    article_entry_id = "article-{}-{}".format(slug[:30], timestamp)

    # Prepare article entry data
    article_data = {
        "fields": {
            "articleType": {
                "en-US": {
                    "sys": {
                        "type": "Link",
                        "linkType": "Entry",
                        "id": "3Do0pdEnkrkuzIQulsIwy3",
                    }
                }
            },
            "cmsLabel": {"en-US": article_title},
            "title": {"en-US": article_title},
            "slug": {"en-US": slug},
            "content": {
                "en-US": [
                    {"sys": {"type": "Link", "linkType": "Entry", "id": component_id}}
                ]
            },
        }
    }

    # Add publication date if available
    publication_date = post_data.get("publicationDate")
    if publication_date:
        print("Adding publication date to article: {}".format(publication_date))
        article_data["fields"]["date"] = {"en-US": publication_date}
    else:
        print("No publication date found in post data")

    # Add author if available
    author_info = post_data.get("author")
    if author_info:
        person_response = get_or_create_person(author_info)
        if person_response:
            person_id = person_response.get("sys", {}).get("id")
            if person_id:
                print(
                    "Adding author to article: {}".format(
                        author_info.get("full_name", "Unknown")
                    )
                )
                article_data["fields"]["author"] = {
                    "en-US": {
                        "sys": {"type": "Link", "linkType": "Entry", "id": person_id}
                    }
                }
            else:
                print("Could not get person ID from response")
        else:
            print("Failed to get or create person for author")
    else:
        print("No author information found in post data")

    # Add featured image if available
    featured_image_url = post_data.get("featuredImage")
    featured_image_asset_id = None
    if featured_image_url:
        print("Uploading featured image: {}".format(featured_image_url))
        featured_image_asset_id = upload_image_asset(
            featured_image_url, "Featured image for " + article_title
        )
        if featured_image_asset_id:
            print("Adding featured image to article")
            article_data["fields"]["featuredImage"] = {
                "en-US": {
                    "sys": {
                        "type": "Link",
                        "linkType": "Asset",
                        "id": featured_image_asset_id,
                    }
                }
            }
        else:
            print("Failed to upload featured image")
    else:
        print("No featured image found in post data")

    # Add tags (categories) if available
    categories = post_data.get("categories", [])
    if categories:
        print("Processing {} categories for tags".format(len(categories)))
        tag_links = []

        for category in categories:
            tag_response = get_or_create_tag(category, featured_image_asset_id)
            if tag_response:
                tag_id = tag_response.get("sys", {}).get("id")
                if tag_id:
                    print("Adding tag to article: {}".format(category))
                    tag_links.append(
                        {"sys": {"type": "Link", "linkType": "Entry", "id": tag_id}}
                    )
                else:
                    print("Could not get tag ID for category: {}".format(category))
            else:
                print("Failed to get or create tag for category: {}".format(category))

        if tag_links:
            article_data["fields"]["tags"] = {"en-US": tag_links}
            print("Added {} tags to article".format(len(tag_links)))
        else:
            print("No valid tags created for article")
    else:
        print("No categories found in post data")

    # Create the article entry
    url = "{}/entries/{}".format(BASE_URL, article_entry_id)

    # Add the required content type header for article
    headers = {
        "Authorization": "Bearer " + CMA_TOKEN,
        "Content-Type": "application/vnd.contentful.management.v1+json",
        "X-Contentful-Content-Type": "article",
    }

    # Handle Unicode for printing
    if isinstance(article_title, unicode):
        title_safe = article_title.encode("utf-8")
    else:
        title_safe = article_title
    print("Creating article: {}".format(title_safe))

    response = make_request(url, method="PUT", data=article_data, headers=headers)

    if response:
        print("Successfully created article: {}".format(article_entry_id))
        return True
    else:
        print("Failed to create article: {}".format(article_title))
        return False


def create_entry(post_data):
    """Create component and article entries"""

    # First create the component entry
    component_response = create_component_entry(post_data)

    if component_response:
        # Then create the article entry that references the component
        article_success = create_article_entry(component_response, post_data)
        return article_success
    else:
        return False


def main():
    """Main function to process the JSON file and upload entries"""

    if len(sys.argv) != 2:
        print("Usage: python contentful_uploader.py <json_file>")
        sys.exit(1)

    json_file = sys.argv[1]

    try:
        with codecs.open(json_file, "r", encoding="utf-8") as f:
            posts = json.load(f)

        print("Loaded {} posts from {}".format(len(posts), json_file))

        # FOR TESTING: Only process a specific range of posts
        start_article = 11  # First article to process (1-based)
        end_article = 11  # Last article to process (1-based, inclusive)

        print(
            "TESTING MODE: Processing articles {} to {}".format(
                start_article, end_article
            )
        )
        posts = posts[start_article - 1 : end_article]  # Convert to 0-based indexing

        success_count = 0
        total_count = len(posts)

        for i, post in enumerate(posts, 1):
            heading = post.get("heading", "Untitled")
            # Handle Unicode for printing
            if isinstance(heading, unicode):
                heading_safe = heading.encode("utf-8")
            else:
                heading_safe = heading
            print("\nProcessing post {}/{}: {}".format(i, total_count, heading_safe))

            if create_entry(post):
                success_count += 1

            # Add a small delay to avoid rate limiting
            time.sleep(1)

        print("\n" + "=" * 50)
        print("Upload completed!")
        print("Successfully uploaded: {}/{}".format(success_count, total_count))

        if success_count < total_count:
            print("Failed uploads: {}".format(total_count - success_count))

    except IOError as e:
        print("Error reading file {}: {}".format(json_file, str(e)))
        sys.exit(1)
    except ValueError as e:
        print("Error parsing JSON: {}".format(str(e)))
        sys.exit(1)
    except Exception as e:
        print("Unexpected error: {}".format(str(e)))
        sys.exit(1)


if __name__ == "__main__":
    main()
