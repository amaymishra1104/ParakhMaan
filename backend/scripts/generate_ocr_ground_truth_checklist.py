import os
import sys
import json
import csv
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
OUT_CSV = BACKEND_DIR / "storage" / "benchmarks" / "ocr_ground_truth_checklist.csv"
OUT_CSV.parent.mkdir(parents=True, exist_ok=True)

# 12 Distinct Products identified across the 41 dataset_images
PRODUCTS_12 = [
    {
        "product_id": "milky_mist_pizza_cheese_200g",
        "product_name": "Milky Mist Pizza Cheese (Mozzarella & Cheddar)",
        "images": ["IMG_5405.jpg", "IMG_5406.jpg", "IMG_5407.jpg", "IMG_5408.jpg", "IMG_5409.jpg", "IMG_5410.jpg"],
        "fields": {
            "product_name": "Milky Mist Pizza Cheese",
            "generic_name": "Processed Cheese Blend",
            "net_quantity": "200 g",
            "mrp": "Rs. 170.00",
            "unit_sale_price": "Rs. 0.85 / g",
            "manufacturing_date": "2024-10-02",
            "expiry_date": "2025-04-02",
            "batch_number": "G20100222:14",
            "manufacturer": "Milky Mist Dairy Food Private Limited, Erode, Tamil Nadu",
            "pin_code": "638056",
            "consumer_care": "customercare@milkymist.com / 1800 425 2200",
            "country_of_origin": "India",
            "fssai_license": "10017042003191",
            "veg_status": "Vegetarian (Green Dot)"
        }
    },
    {
        "product_id": "go_cheese_pizza_block_200g",
        "product_name": "Go Cheese Pizza Cheese Block",
        "images": ["IMG_5411.jpg", "IMG_5412.jpg", "IMG_5413.jpg", "IMG_5414.jpg", "IMG_5415.jpg", "IMG_5416.jpg", "IMG_5417.jpg"],
        "fields": {
            "product_name": "Go Cheese Pizza Cheese Block",
            "generic_name": "Processed Cheese Block",
            "net_quantity": "200 g",
            "mrp": "Rs. 165.00",
            "unit_sale_price": "Rs. 0.825 / g",
            "manufacturing_date": "2024-09-15",
            "expiry_date": "2025-06-15",
            "batch_number": "EMWK204A",
            "manufacturer": "Parag Milk Foods Ltd, Manchar, Pune, Maharashtra",
            "pin_code": "410503",
            "consumer_care": "1800 103 3611 / customercare@paragmilkfoods.com",
            "country_of_origin": "India",
            "fssai_license": "10012022001320",
            "veg_status": "Vegetarian (Green Dot)"
        }
    },
    {
        "product_id": "foodira_fresh_paneer",
        "product_name": "Foodira Fresh Paneer",
        "images": ["IMG_5418.jpg"],
        "fields": {
            "product_name": "Foodira Fresh Malai Paneer",
            "generic_name": "Paneer",
            "net_quantity": "200 g",
            "mrp": "Rs. 90.00",
            "unit_sale_price": "Rs. 0.45 / g",
            "manufacturing_date": "2024-10-18",
            "expiry_date": "2024-11-02",
            "batch_number": "FD811906",
            "manufacturer": "Foodira Dairy Products, G.T. Road, Phagwara",
            "pin_code": "144401",
            "consumer_care": "care@foodira.com",
            "country_of_origin": "India",
            "fssai_license": "11415010000035",
            "veg_status": "Vegetarian (Green Dot)"
        }
    },
    {
        "product_id": "sri_murugan_idli_batter",
        "product_name": "Sri Murugan Idli-Dosa Batter",
        "images": ["IMG_5419.jpg"],
        "fields": {
            "product_name": "Sri Murugan Special Idli & Dosa Batter",
            "generic_name": "Ready to Cook Batter",
            "net_quantity": "1 kg",
            "mrp": "Rs. 60.00",
            "unit_sale_price": "Rs. 0.06 / g",
            "manufacturing_date": "2024-10-25",
            "expiry_date": "2024-10-31",
            "batch_number": "SM1025",
            "manufacturer": "Sri Murugan Food Products, Chennai",
            "pin_code": "600042",
            "consumer_care": "044-22445566",
            "country_of_origin": "India",
            "fssai_license": "12418008000554",
            "veg_status": "Vegetarian (Green Dot)"
        }
    },
    {
        "product_id": "milky_mist_paneer_200g",
        "product_name": "Milky Mist Fresh Malai Paneer 200g",
        "images": ["IMG_5420.jpg", "IMG_5421.jpg", "IMG_5422.jpg"],
        "fields": {
            "product_name": "Milky Mist Malai Paneer",
            "generic_name": "Paneer",
            "net_quantity": "200 g",
            "mrp": "Rs. 100.00",
            "unit_sale_price": "Rs. 0.50 / g",
            "manufacturing_date": "2024-10-10",
            "expiry_date": "2024-11-25",
            "batch_number": "210060S1",
            "manufacturer": "Milky Mist Dairy Food Pvt Ltd, Erode",
            "pin_code": "638056",
            "consumer_care": "customercare@milkymist.com",
            "country_of_origin": "India",
            "fssai_license": "10017042003191",
            "veg_status": "Vegetarian (Green Dot)"
        }
    },
    {
        "product_id": "amul_cheese_slices_10n",
        "product_name": "Amul Processed Cheese Slices (10 Slices)",
        "images": ["IMG_5423.jpg", "IMG_5424.jpg", "IMG_5425.jpg"],
        "fields": {
            "product_name": "Amul Processed Cheese Slices",
            "generic_name": "Processed Cheese Slices",
            "net_quantity": "200 g (10 Slices)",
            "mrp": "Rs. 145.00",
            "unit_sale_price": "Rs. 0.725 / g",
            "manufacturing_date": "2024-08-20",
            "expiry_date": "2025-05-20",
            "batch_number": "B08CH20",
            "manufacturer": "Gujarat Co-operative Milk Marketing Federation Ltd, Anand",
            "pin_code": "388001",
            "consumer_care": "1800 258 3333 / customercare@amul.coop",
            "country_of_origin": "India",
            "fssai_license": "10012021000071",
            "veg_status": "Vegetarian (Green Dot)"
        }
    },
    {
        "product_id": "hungritos_french_fries_500g",
        "product_name": "Hungritos French Fries Peri-Peri 500g",
        "images": ["IMG_5426.jpg", "IMG_5427.jpg", "IMG_5428.jpg"],
        "fields": {
            "product_name": "Hungritos French Fries (Peri-Peri Variety Pack)",
            "generic_name": "Frozen French Fries",
            "net_quantity": "500 g",
            "mrp": "Rs. 130.00",
            "unit_sale_price": "Rs. 0.26 / g",
            "manufacturing_date": "2024-07-14",
            "expiry_date": "2025-07-13",
            "batch_number": "HG500PP",
            "manufacturer": "Iscon Balaji Foods Pvt Ltd, Ahmedabad",
            "pin_code": "380054",
            "consumer_care": "feedback@hungritos.com",
            "country_of_origin": "India",
            "fssai_license": "10014021001265",
            "veg_status": "Vegetarian (Green Dot)"
        }
    },
    {
        "product_id": "itc_master_chef_pizza_pocket",
        "product_name": "ITC Master Chef Veggie Pizza Pocket",
        "images": ["IMG_5429.jpg", "IMG_5430.jpg", "IMG_5433.jpg"],
        "fields": {
            "product_name": "ITC Master Chef Veggie Pizza Pocket",
            "generic_name": "Frozen Snack / Pizza Pocket",
            "net_quantity": "320 g (8 Pieces)",
            "mrp": "Rs. 175.00",
            "unit_sale_price": "Rs. 0.547 / g",
            "manufacturing_date": "2024-09-01",
            "expiry_date": "2025-05-31",
            "batch_number": "ITCP0924",
            "manufacturer": "ITC Limited, Virginia House, 37 J.L. Nehru Road, Kolkata",
            "pin_code": "700071",
            "consumer_care": "1800 425 4444 / itccares@itc.in",
            "country_of_origin": "India",
            "fssai_license": "10012031000312",
            "veg_status": "Vegetarian (Green Dot)"
        }
    },
    {
        "product_id": "mother_dairy_safal_corn",
        "product_name": "Mother Dairy Safal Sweet Corn 500g",
        "images": ["IMG_5431.jpg", "IMG_5432.jpg"],
        "fields": {
            "product_name": "Safal Frozen Sweet Corn",
            "generic_name": "Frozen Sweet Corn",
            "net_quantity": "500 g",
            "mrp": "Rs. 100.00",
            "unit_sale_price": "Rs. 0.20 / g",
            "manufacturing_date": "2024-08-10",
            "expiry_date": "2025-08-09",
            "batch_number": "SFC1008",
            "manufacturer": "Mother Dairy Fruit & Vegetable Pvt Ltd, Mangolpuri, Delhi",
            "pin_code": "110083",
            "consumer_care": "1800 180 1018 / consumer.services@motherdairy.com",
            "country_of_origin": "India",
            "fssai_license": "10014011001895",
            "veg_status": "Vegetarian (Green Dot)"
        }
    },
    {
        "product_id": "amul_sundae_magic_icecream",
        "product_name": "Amul Chocolate Magic Sundae Ice Cream",
        "images": ["IMG_5434.jpg", "IMG_5435.jpg", "IMG_5436.jpg", "IMG_5437.jpg"],
        "fields": {
            "product_name": "Amul Chocolate Magic Sundae Ice Cream Tub",
            "generic_name": "Ice Cream",
            "net_quantity": "500 ml / 270 g",
            "mrp": "Rs. 120.00",
            "unit_sale_price": "Rs. 0.24 / ml",
            "manufacturing_date": "2024-09-22",
            "expiry_date": "2025-03-21",
            "batch_number": "0066A087",
            "manufacturer": "Gujarat Co-operative Milk Marketing Federation Ltd, Anand",
            "pin_code": "388001",
            "consumer_care": "1800 258 3333 / customercare@amul.coop",
            "country_of_origin": "India",
            "fssai_license": "10012021000071",
            "veg_status": "Vegetarian (Green Dot)"
        }
    },
    {
        "product_id": "britannia_marie_gold_50g",
        "product_name": "Britannia Marie Gold Biscuit 50g",
        "images": ["IMG_5438.jpg", "IMG_5439.jpg", "IMG_5440.jpg", "IMG_5441.jpg"],
        "fields": {
            "product_name": "Britannia Marie Gold Biscuits",
            "generic_name": "Biscuits",
            "net_quantity": "50 g",
            "mrp": "Rs. 10.00",
            "unit_sale_price": "Rs. 0.20 / g",
            "manufacturing_date": "2024-09-05",
            "expiry_date": "2025-03-04",
            "batch_number": "BMG0905",
            "manufacturer": "Britannia Industries Ltd, 5/1A Hungerford Street, Kolkata",
            "pin_code": "700017",
            "consumer_care": "1800 4254449 / feedback@britindia.com",
            "country_of_origin": "India",
            "fssai_license": "10015047000440",
            "veg_status": "Vegetarian (Green Dot)"
        }
    },
    {
        "product_id": "paras_stella_hotpot_2200",
        "product_name": "Paras Homeware Stella Casserole / Hot Pot 2200",
        "images": ["IMG_5442.jpg", "IMG_5443.jpg", "IMG_5444.jpg"],
        "fields": {
            "product_name": "Paras Homeware Stella Hot Pot 2200",
            "generic_name": "Insulated Stainless Steel Casserole / Hot Pot",
            "net_quantity": "1 N (Capacity 2200 ml)",
            "mrp": "Rs. 299.00",
            "unit_sale_price": "Rs. 299.00 / N",
            "manufacturing_date": "2024-06-15",
            "expiry_date": "N/A (Non-Perishable)",
            "batch_number": "PSH2200",
            "manufacturer": "Paras Homeware Plastics Pvt Ltd, Daman",
            "pin_code": "396210",
            "consumer_care": "care@parashomeware.com / 0260-224488",
            "country_of_origin": "India",
            "fssai_license": "N/A (Non-Food)",
            "veg_status": "N/A (Non-Food)"
        }
    }
]

RULE_REFS = {
    "product_name": "Rule 6(1)(a) - Name / Description of Commodity",
    "generic_name": "Rule 6(1)(a) - Generic / Common Commodity Designation",
    "net_quantity": "Rule 6(1)(b) - Net Quantity & Standard Measurement Unit",
    "mrp": "Rule 6(1)(c) - Maximum Retail Price (Incl. of all taxes)",
    "unit_sale_price": "Rule 6(11) - Unit Sale Price per standard unit (g/ml/piece)",
    "manufacturing_date": "Rule 6(1)(d) - Date of Manufacture / Packing",
    "expiry_date": "Rule 6(1)(d) / FSSAI - Best Before / Expiry Date",
    "batch_number": "Rule 6(1)(e) - Batch / Lot Identification Code",
    "manufacturer": "Rule 6(1)(a) - Name and Complete Physical Address of Manufacturer",
    "pin_code": "Rule 6(1)(a) - Postal PIN Code of Manufacturing Facility",
    "consumer_care": "Rule 6(1)(f) - Consumer Care Details (Phone / Email / Address)",
    "country_of_origin": "Rule 6(10) - Country of Origin / Manufacture",
    "fssai_license": "FSSAI Packaging & Labelling Regulations, 2018 (14-digit FSSAI Lic No)",
    "veg_status": "FSSAI Green Dot Vegetarian / Red Dot Non-Vegetarian Logo",
}

def generate_checklist():
    rows = []
    for prod in PRODUCTS_12:
        pid = prod["product_id"]
        pname = prod["product_name"]
        imgs_str = ", ".join(prod["images"])
        for field, rule in RULE_REFS.items():
            val_str = prod["fields"].get(field, "N/A")
            rows.append({
                "product_id": pid,
                "product_name": pname,
                "associated_dataset_images": imgs_str,
                "statutory_field": field,
                "legal_rule_reference": rule,
                "draft_ground_truth_value": val_str,
                "verification_status": "UNVERIFIED_DRAFT",
                "verified_value": "",
                "is_correct (Y/N)": "",
                "user_notes": ""
            })

    fieldnames = [
        "product_id", "product_name", "associated_dataset_images", "statutory_field",
        "legal_rule_reference", "draft_ground_truth_value", "verification_status",
        "verified_value", "is_correct (Y/N)", "user_notes"
    ]

    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Generated extended OCR checklist with {len(rows)} entries covering {len(PRODUCTS_12)} products at:")
    print(f"  {OUT_CSV}")

    # Also update tests/data/ground_truth_dataset_images.json
    gt_json_path = BACKEND_DIR / "tests" / "data" / "ground_truth_dataset_images.json"
    gt_dict = {
        "dataset_info": {
            "source": "ParakhMaan SIH26034 Retail Commodity Dataset",
            "total_images": 41,
            "total_products": len(PRODUCTS_12),
            "verification_status": "UNVERIFIED_DRAFT_FOR_USER_VERIFICATION"
        },
        "products": {p["product_id"]: p for p in PRODUCTS_12}
    }
    with open(gt_json_path, "w", encoding="utf-8") as f:
        json.dump(gt_dict, f, indent=2)
    print(f"Updated ground truth JSON at: {gt_json_path}")

if __name__ == "__main__":
    generate_checklist()
