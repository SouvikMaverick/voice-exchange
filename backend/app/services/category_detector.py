"""Intelligent detection of listing types and category-specific field requirements."""
from enum import Enum
from typing import TypedDict


class ListingType(str, Enum):
    """High-level listing type classification."""
    BUSINESS_RESOURCE = "business_resource"  # Kitchen, cold storage, vehicles, machinery
    REAL_ESTATE = "real_estate"              # Apartments, commercial property, land
    PRODUCTS = "products"                    # Retail products and inventory
    VEHICLES = "vehicles"                    # Cars, two-wheelers, delivery
    OTHER = "other"


class FieldRequirement(TypedDict):
    """Definition of required/optional fields for a category."""
    required: list[str]
    optional: list[str]
    example_values: dict


CATEGORY_SPECS: dict[str, dict] = {
    # Business & Commercial
    "commercial_kitchen": {
        "type": ListingType.BUSINESS_RESOURCE,
        "fields": {
            "required": ["name", "location", "price_amount", "price_unit", "availability"],
            "optional": ["capacity", "equipment", "facilities", "access_conditions", "contact_preferences"],
            "example_values": {
                "capacity": "1500 sq ft, can handle 50+ orders/day",
                "equipment": ["Commercial oven", "Cold storage", "Prep table", "Delivery access"],
                "facilities": ["High ceiling", "Drainage", "Ventilation", "Gas connection"],
            }
        },
        "guidance": "Provide kitchen size, cooking equipment, cold storage capacity, and peak order handling capability."
    },
    "cold_storage": {
        "type": ListingType.BUSINESS_RESOURCE,
        "fields": {
            "required": ["name", "location", "price_amount", "price_unit", "capacity", "availability"],
            "optional": ["equipment", "facilities", "access_conditions"],
            "example_values": {
                "capacity": "500 kg capacity, maintains -18°C",
                "equipment": ["Deep freezer", "Temperature controller", "Shelving"],
                "facilities": ["24/7 access", "Backup power", "Security"],
            }
        },
        "guidance": "Specify temperature range, storage capacity, and type of items (frozen goods, fresh, etc.)."
    },
    "warehouse": {
        "type": ListingType.BUSINESS_RESOURCE,
        "fields": {
            "required": ["name", "location", "price_amount", "price_unit", "capacity", "availability"],
            "optional": ["equipment", "facilities", "access_conditions"],
            "example_values": {
                "capacity": "5000 sq ft, 20 ft height, can store 10 tonnes",
                "equipment": ["Shelving", "Racking system", "Forklift"],
                "facilities": ["High ceiling", "Loading dock", "Security", "CCTV"],
            }
        },
        "guidance": "Provide square footage, ceiling height, weight capacity, and type of goods storable."
    },
    "workspace": {
        "type": ListingType.BUSINESS_RESOURCE,
        "fields": {
            "required": ["name", "location", "price_amount", "price_unit", "capacity", "availability"],
            "optional": ["facilities", "equipment", "access_conditions"],
            "example_values": {
                "capacity": "10 seats, 1200 sq ft",
                "facilities": ["High-speed internet", "Meeting room", "Parking", "Pantry", "24/7 access"],
                "equipment": ["Desks", "Chairs", "Whiteboard"],
            }
        },
        "guidance": "Mention number of seats, meeting rooms, WiFi quality, and any amenities."
    },
    "kitchen_equipment": {
        "type": ListingType.BUSINESS_RESOURCE,
        "fields": {
            "required": ["name", "price_amount", "price_unit"],
            "optional": ["capacity", "equipment", "condition", "usage"],
            "example_values": {
                "name": "Commercial oven 2 tray capacity",
                "equipment": ["Stainless steel", "Gas-fired", "Temperature control"],
            }
        },
        "guidance": "List the equipment type, size, power requirements, and condition."
    },
    "machinery": {
        "type": ListingType.BUSINESS_RESOURCE,
        "fields": {
            "required": ["name", "location", "price_amount", "price_unit"],
            "optional": ["capacity", "equipment", "condition"],
            "example_values": {
                "name": "CNC machine, 3-axis, 2kW",
                "capacity": "Max 500mm x 300mm workpiece",
            }
        },
        "guidance": "Provide machine specs, power consumption, maintenance status, and production capacity."
    },
    
    # Vehicles & Logistics
    "cars": {
        "type": ListingType.VEHICLES,
        "fields": {
            "required": ["name", "price_amount", "price_unit", "location"],
            "optional": ["capacity", "equipment", "condition", "year", "mileage"],
            "example_values": {
                "name": "2020 Maruti Swift, automatic, Silver",
                "capacity": "5 seats, 268L boot",
                "equipment": ["Power steering", "Air conditioning", "ABS"],
            }
        },
        "guidance": "Include make, model, year, transmission, fuel type, mileage, and rental rate."
    },
    "two_wheeler": {
        "type": ListingType.VEHICLES,
        "fields": {
            "required": ["name", "price_amount", "price_unit", "location"],
            "optional": ["capacity", "condition", "year"],
            "example_values": {
                "name": "2019 Honda CB150R, sports bike",
                "condition": "Well maintained, regularly serviced",
            }
        },
        "guidance": "Provide bike model, year, engine capacity (cc), and maintenance history."
    },
    "delivery": {
        "type": ListingType.VEHICLES,
        "fields": {
            "required": ["name", "location", "price_amount", "price_unit"],
            "optional": ["capacity", "equipment", "availability"],
            "example_values": {
                "name": "Mini truck, Ashok Leyland, 2 tonne capacity",
                "capacity": "2 tonnes, 10ft x 6ft cargo area",
                "equipment": ["GPS tracking", "Temperature control"],
            }
        },
        "guidance": "State vehicle type, cargo capacity, fuel type, and service area."
    },
    
    # Real Estate
    "apartments": {
        "type": ListingType.REAL_ESTATE,
        "fields": {
            "required": ["name", "location", "price_amount", "price_unit", "capacity"],
            "optional": ["facilities", "access_conditions", "duration"],
            "example_values": {
                "name": "2 BHK furnished apartment, East facing",
                "capacity": "2 bedrooms, 1 kitchen, 1 bathroom, 950 sqft",
                "facilities": ["Balcony", "Parking", "Water supply", "Generator", "Security"],
            }
        },
        "guidance": "Include BHK count, furnishing status, square footage, amenities, and lease terms."
    },
    "commercial_property": {
        "type": ListingType.REAL_ESTATE,
        "fields": {
            "required": ["name", "location", "price_amount", "price_unit", "capacity"],
            "optional": ["facilities", "access_conditions"],
            "example_values": {
                "name": "Commercial space on main road, Koramangala",
                "capacity": "2000 sq ft, ground floor",
                "facilities": ["High footfall area", "Parking", "Loading space"],
            }
        },
        "guidance": "Provide square footage, floor level, visibility/footfall, and type of business suitable."
    },
    "land": {
        "type": ListingType.REAL_ESTATE,
        "fields": {
            "required": ["name", "location", "price_amount", "price_unit", "capacity"],
            "optional": ["access_conditions"],
            "example_values": {
                "name": "Residential plot, corner plot, 30x40 ft",
                "capacity": "1200 sq ft, 30x40 feet, Corner plot",
            }
        },
        "guidance": "Provide dimensions, total area, plot orientation, and allowed usage type."
    },
    
    # Retail & Products
    "products": {
        "type": ListingType.PRODUCTS,
        "fields": {
            "required": ["name", "price_amount", "category"],
            "optional": ["capacity", "description", "condition"],
            "example_values": {
                "name": "Organic turmeric powder, 500g pack",
                "capacity": "Available: 100 packs",
                "description": "Freshly ground, no additives, good color",
            }
        },
        "guidance": "List product name, quantity available, unit price, and key features/quality indicators."
    },
    "shelf_inventory": {
        "type": ListingType.PRODUCTS,
        "fields": {
            "required": ["name", "location", "price_amount", "price_unit"],
            "optional": ["capacity", "equipment", "facilities"],
            "example_values": {
                "name": "Retail shelf inventory - Spices & Condiments",
                "capacity": "200+ SKUs, wholesale rates available",
                "equipment": ["Display shelves", "Lighting", "Temperature control"],
            }
        },
        "guidance": "Provide shelf location, number of SKUs, inventory categories, and wholesale details."
    },
    "retail_space": {
        "type": ListingType.REAL_ESTATE,
        "fields": {
            "required": ["name", "location", "price_amount", "price_unit", "capacity"],
            "optional": ["facilities", "access_conditions"],
            "example_values": {
                "name": "Retail shop in busy market",
                "capacity": "500 sq ft, ground floor",
                "facilities": ["High visibility", "Good parking", "Street frontage"],
            }
        },
        "guidance": "Include shop size, location visibility, foot traffic, and parking availability."
    },
    
    # Event Equipment
    "event_equipment": {
        "type": ListingType.BUSINESS_RESOURCE,
        "fields": {
            "required": ["name", "price_amount", "price_unit"],
            "optional": ["capacity", "equipment"],
            "example_values": {
                "name": "Aluminium chairs and tables set - 100 pcs",
                "capacity": "100 chairs, 25 tables",
                "equipment": ["Stacking chairs", "Folding tables", "Delivery available"],
            }
        },
        "guidance": "List the equipment quantity, type, and delivery/setup options."
    },
    
    # Other
    "other": {
        "type": ListingType.OTHER,
        "fields": {
            "required": ["name", "price_amount", "price_unit"],
            "optional": ["capacity", "description"],
            "example_values": {}
        },
        "guidance": "Please provide as much detail as possible about what you're listing."
    },
}


def get_listing_type(category: str) -> ListingType:
    """Get the high-level listing type for a category."""
    spec = CATEGORY_SPECS.get(category)
    if spec:
        return spec.get("type", ListingType.OTHER)
    return ListingType.OTHER


def get_category_guidance(category: str) -> str:
    """Get user-friendly guidance for a specific category."""
    spec = CATEGORY_SPECS.get(category)
    if spec:
        return spec.get("guidance", "")
    return "Please provide details about your listing."


def get_required_fields(category: str) -> list[str]:
    """Get the required fields for a category."""
    spec = CATEGORY_SPECS.get(category)
    if spec:
        return spec.get("fields", {}).get("required", [])
    return ["name", "price_amount"]


def get_optional_fields(category: str) -> list[str]:
    """Get the optional fields for a category."""
    spec = CATEGORY_SPECS.get(category)
    if spec:
        return spec.get("fields", {}).get("optional", [])
    return []


def categorize_text(text: str) -> tuple[str, float]:
    """Detect listing type from text and return (category, confidence)."""
    from ..domain import CATEGORY_KEYWORDS
    
    text_lower = text.lower()
    matches: dict[str, int] = {}
    
    for category, keywords in CATEGORY_KEYWORDS:
        for keyword in keywords:
            if keyword.lower() in text_lower:
                matches[category] = matches.get(category, 0) + 1
    
    if not matches:
        return "other", 0.0
    
    top_category = max(matches, key=matches.get)
    max_matches = matches[top_category]
    confidence = min(1.0, max_matches / 3.0)  # Normalize to 0-1
    
    return top_category, confidence


def build_category_aware_prompt(category: str, text: str) -> str:
    """Build a category-aware prompt for the LLM to parse listings."""
    spec = CATEGORY_SPECS.get(category)
    if not spec:
        spec = CATEGORY_SPECS.get("other")
    
    required = spec.get("fields", {}).get("required", [])
    optional = spec.get("fields", {}).get("optional", [])
    guidance = spec.get("guidance", "")
    examples = spec.get("fields", {}).get("example_values", {})
    
    prompt = (
        f"Extract listing fields for a '{category}' (category classification). {guidance}\n"
        f"Required fields: {', '.join(required)}\n"
        f"Optional fields: {', '.join(optional)}\n"
    )
    
    if examples:
        prompt += "Examples:\n"
        for field, value in examples.items():
            if isinstance(value, list):
                prompt += f"  {field}: {', '.join(value)}\n"
            else:
                prompt += f"  {field}: {value}\n"
    
    prompt += f"\nUser text: {text}"
    return prompt
