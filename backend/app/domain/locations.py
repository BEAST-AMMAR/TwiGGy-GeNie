"""Indian States/UTs -> Cities & Districts catalog + nearest active delivery city mapping.

The 6 active dataset cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune) come from
twiggy_genie_v1/restaurants.json. Users can still enter any Indian state, district/city,
and street address cleanly without hardcoded single-line text boxes.
"""

from __future__ import annotations

from typing import Any

from app.domain.constants import CITY_CENTERS
from app.domain.rules import haversine_km

ACTIVE_DELIVERY_CITIES: tuple[str, ...] = tuple(sorted(CITY_CENTERS.keys()))

# Major Indian States & UTs with districts/cities and approximate state coords for nearest-hub lookup.
INDIAN_STATES: list[dict[str, Any]] = [
    {
        "state": "Karnataka",
        "lat": 12.9716,
        "lng": 77.5946,
        "cities": [
            {"name": "Bengaluru", "active": True, "areas": ["Indiranagar", "Koramangala", "Whitefield", "HSR Layout", "Jayanagar", "MG Road", "BTM Layout", "Electronic City", "Malleshwaram", "Hebbal"]},
            {"name": "Mysuru", "active": False, "areas": ["Gokulam", "Vijayanagar", "Saraswathipuram", "Kuvempunagar"]},
            {"name": "Mangaluru", "active": False, "areas": ["Kadri", "Bejai", "Hampankatta", "Surathkal"]},
            {"name": "Hubballi-Dharwad", "active": False, "areas": ["Vidyanagar", "Gokul Road", "Keshwapur"]},
            {"name": "Belagavi", "active": False, "areas": ["Tilakwadi", "Camp", "Hindwadi"]},
            {"name": "Shivamogga", "active": False, "areas": ["Gandhi Nagar", "Vinoba Nagar"]},
        ],
    },
    {
        "state": "Maharashtra",
        "lat": 19.0760,
        "lng": 72.8777,
        "cities": [
            {"name": "Mumbai", "active": True, "areas": ["Bandra West", "Andheri West", "Andheri East", "Powai", "Lower Parel", "Dadar", "Juhu", "Colaba", "Goregaon", "Malad"]},
            {"name": "Pune", "active": True, "areas": ["Koregaon Park", "Viman Nagar", "Baner", "Hinjewadi", "Kothrud", "Wakad", "Aundh", "Kalyani Nagar", "Shivajinagar", "Hadapsar"]},
            {"name": "Thane", "active": False, "areas": ["Ghodbunder Road", "Majiwada", "Naupada", "Vartak Nagar"]},
            {"name": "Navi Mumbai", "active": False, "areas": ["Vashi", "Nerul", "Kharghar", "Belapur"]},
            {"name": "Nagpur", "active": False, "areas": ["Dharampeth", "Sitabuldi", "Civil Lines"]},
            {"name": "Nashik", "active": False, "areas": ["College Road", "Gangapur Road", "Indira Nagar"]},
            {"name": "Aurangabad (Chh. Sambhajinagar)", "active": False, "areas": ["CIDCO", "Garkheda", "Nirala Bazar"]},
        ],
    },
    {
        "state": "Delhi (NCT)",
        "lat": 28.6139,
        "lng": 77.2090,
        "cities": [
            {"name": "Delhi", "active": True, "areas": ["Connaught Place", "Hauz Khas", "Saket", "Karol Bagh", "Dwarka", "Rohini", "Lajpat Nagar", "Greater Kailash", "Vasant Kunj", "Pitampura"]},
            {"name": "New Delhi", "active": True, "hub_city": "Delhi", "areas": ["Chanakyapuri", "Khan Market", "Lodhi Colony", "Rajendra Place"]},
        ],
    },
    {
        "state": "Telangana",
        "lat": 17.3850,
        "lng": 78.4867,
        "cities": [
            {"name": "Hyderabad", "active": True, "areas": ["Banjara Hills", "Jubilee Hills", "Gachibowli", "HITEC City", "Madhapur", "Kondapur", "Begumpet", "Kukatpally", "Secunderabad", "Ameerpet"]},
            {"name": "Warangal", "active": False, "areas": ["Hanamkonda", "Kazipet", "Subedari"]},
            {"name": "Nizamabad", "active": False, "areas": ["Khaleelwadi", "Vinayak Nagar"]},
            {"name": "Karimnagar", "active": False, "areas": ["Mankammathota", "Jyothinagar"]},
        ],
    },
    {
        "state": "Tamil Nadu",
        "lat": 13.0827,
        "lng": 80.2707,
        "cities": [
            {"name": "Chennai", "active": True, "areas": ["T. Nagar", "Adyar", "Velachery", "Anna Nagar", "OMR", "Mylapore", "Nungambakkam", "Guindy", "Porur", "Besant Nagar"]},
            {"name": "Coimbatore", "active": False, "areas": ["RS Puram", "Gandhipuram", "Peelamedu", "Saibaba Colony"]},
            {"name": "Madurai", "active": False, "areas": ["KK Nagar", "Anna Nagar", "Goripalayam"]},
            {"name": "Tiruchirappalli", "active": False, "areas": ["Thillai Nagar", "Srirangam", "Cantonment"]},
            {"name": "Salem", "active": False, "areas": ["Fairlands", "Hasthampatti"]},
        ],
    },
    {
        "state": "Haryana",
        "lat": 28.4595,
        "lng": 77.0266,
        "cities": [
            {"name": "Gurugram", "active": False, "hub_city": "Delhi", "areas": ["DLF Cyber City", "Sohna Road", "Golf Course Road", "MG Road", "Sector 29"]},
            {"name": "Faridabad", "active": False, "hub_city": "Delhi", "areas": ["NIT", "Sector 15", "Ballabgarh"]},
            {"name": "Chandigarh / Panchkula", "active": False, "hub_city": "Delhi", "areas": ["Sector 17", "Sector 35", "Sector 20"]},
        ],
    },
    {
        "state": "Uttar Pradesh",
        "lat": 26.8467,
        "lng": 80.9462,
        "cities": [
            {"name": "Noida", "active": False, "hub_city": "Delhi", "areas": ["Sector 18", "Sector 62", "Sector 137", "Greater Noida"]},
            {"name": "Lucknow", "active": False, "hub_city": "Delhi", "areas": ["Gomti Nagar", "Hazratganj", "Aliganj", "Indira Nagar"]},
            {"name": "Kanpur", "active": False, "hub_city": "Delhi", "areas": ["Civil Lines", "Swaroop Nagar", "Kakadeo"]},
            {"name": "Agra", "active": False, "hub_city": "Delhi", "areas": ["Sanjay Place", "Tajganj", "Kamla Nagar"]},
            {"name": "Varanasi", "active": False, "hub_city": "Delhi", "areas": ["Lanka", "Sigra", "Bhelupur"]},
            {"name": "Prayagraj", "active": False, "hub_city": "Delhi", "areas": ["Civil Lines", "Katra"]},
        ],
    },
    {
        "state": "Gujarat",
        "lat": 23.0225,
        "lng": 72.5714,
        "cities": [
            {"name": "Ahmedabad", "active": False, "hub_city": "Mumbai", "areas": ["SG Highway", "Navrangpura", "Satellite", "Bopal", "Prahlad Nagar"]},
            {"name": "Surat", "active": False, "hub_city": "Mumbai", "areas": ["Vesu", "Adajan", "City Light", "Piplod"]},
            {"name": "Vadodara", "active": False, "hub_city": "Mumbai", "areas": ["Alkapuri", "Fatehgunj", "Gotri"]},
            {"name": "Rajkot", "active": False, "hub_city": "Mumbai", "areas": ["Kalawad Road", "Yagnik Road"]},
        ],
    },
    {
        "state": "Rajasthan",
        "lat": 26.9124,
        "lng": 75.7873,
        "cities": [
            {"name": "Jaipur", "active": False, "hub_city": "Delhi", "areas": ["Malviya Nagar", "Vaishali Nagar", "C-Scheme", "Mansarovar"]},
            {"name": "Udaipur", "active": False, "hub_city": "Mumbai", "areas": ["Hiran Magri", "Fatehpura"]},
            {"name": "Jodhpur", "active": False, "hub_city": "Delhi", "areas": ["Sardarpura", "Ratanada"]},
            {"name": "Kota", "active": False, "hub_city": "Delhi", "areas": ["Talwandi", "Dadabari"]},
        ],
    },
    {
        "state": "West Bengal",
        "lat": 22.5726,
        "lng": 88.3639,
        "cities": [
            {"name": "Kolkata", "active": False, "hub_city": "Hyderabad", "areas": ["Park Street", "Salt Lake", "Ballygunge", "New Town", "Howrah"]},
            {"name": "Siliguri", "active": False, "hub_city": "Delhi", "areas": ["Sevoke Road", "Hakim Para"]},
            {"name": "Durgapur", "active": False, "hub_city": "Hyderabad", "areas": ["City Centre", "Benachity"]},
        ],
    },
    {
        "state": "Kerala",
        "lat": 9.9312,
        "lng": 76.2673,
        "cities": [
            {"name": "Kochi", "active": False, "hub_city": "Chennai", "areas": ["Kakkanad", "Edappally", "Fort Kochi", "Panampilly Nagar"]},
            {"name": "Thiruvananthapuram", "active": False, "hub_city": "Chennai", "areas": ["Technopark", "Pattom", "Kowdiar"]},
            {"name": "Kozhikode", "active": False, "hub_city": "Bengaluru", "areas": ["Mavoor Road", "Nadakkavu"]},
            {"name": "Thrissur", "active": False, "hub_city": "Chennai", "areas": ["Round North", "Punkunnam"]},
        ],
    },
    {
        "state": "Andhra Pradesh",
        "lat": 16.5062,
        "lng": 80.6480,
        "cities": [
            {"name": "Visakhapatnam", "active": False, "hub_city": "Hyderabad", "areas": ["MVP Colony", "Dwaraka Nagar", "Gajuwaka"]},
            {"name": "Vijayawada", "active": False, "hub_city": "Hyderabad", "areas": ["Benz Circle", "Governorpet"]},
            {"name": "Tirupati", "active": False, "hub_city": "Chennai", "areas": ["Tiruchanur Road", "Air Bypass Road"]},
        ],
    },
    {
        "state": "Madhya Pradesh",
        "lat": 22.7196,
        "lng": 75.8577,
        "cities": [
            {"name": "Indore", "active": False, "hub_city": "Pune", "areas": ["Vijay Nagar", "Palasia", "Bhawarkua"]},
            {"name": "Bhopal", "active": False, "hub_city": "Pune", "areas": ["Arera Colony", "MP Nagar", "Kolar Road"]},
            {"name": "Jabalpur", "active": False, "hub_city": "Hyderabad", "areas": ["Civil Lines", "Napier Town"]},
        ],
    },
    {
        "state": "Punjab",
        "lat": 30.9010,
        "lng": 75.8573,
        "cities": [
            {"name": "Chandigarh", "active": False, "hub_city": "Delhi", "areas": ["Sector 17", "Sector 22", "Sector 35", "Sector 43"]},
            {"name": "Ludhiana", "active": False, "hub_city": "Delhi", "areas": ["Model Town", "Sarabha Nagar"]},
            {"name": "Amritsar", "active": False, "hub_city": "Delhi", "areas": ["Ranjit Avenue", "Lawrence Road"]},
        ],
    },
    {
        "state": "Bihar",
        "lat": 25.5941,
        "lng": 85.1376,
        "cities": [
            {"name": "Patna", "active": False, "hub_city": "Delhi", "areas": ["Boring Road", "Kankarbagh", "Bailey Road"]},
            {"name": "Gaya", "active": False, "hub_city": "Delhi", "areas": ["Civil Lines", "AP Colony"]},
        ],
    },
    {
        "state": "Odisha",
        "lat": 20.2961,
        "lng": 85.8245,
        "cities": [
            {"name": "Bhubaneswar", "active": False, "hub_city": "Hyderabad", "areas": ["Patia", "Saheed Nagar", "Jaydev Vihar"]},
            {"name": "Cuttack", "active": False, "hub_city": "Hyderabad", "areas": ["CDA Sector", "Buxi Bazar"]},
        ],
    },
    {
        "state": "Assam",
        "lat": 26.1445,
        "lng": 91.7362,
        "cities": [
            {"name": "Guwahati", "active": False, "hub_city": "Hyderabad", "areas": ["GS Road", "Beltola", "Zoo Road"]},
        ],
    },
    {
        "state": "Goa",
        "lat": 15.2993,
        "lng": 74.1240,
        "cities": [
            {"name": "Panaji", "active": False, "hub_city": "Pune", "areas": ["Miramar", "Dona Paula", "Fontainhas"]},
            {"name": "Margao", "active": False, "hub_city": "Pune", "areas": ["Fatorda", "Navelim"]},
        ],
    },
    {
        "state": "Uttarakhand",
        "lat": 30.3165,
        "lng": 78.0322,
        "cities": [
            {"name": "Dehradun", "active": False, "hub_city": "Delhi", "areas": ["Rajpur Road", "Jakhan", "Clement Town"]},
        ],
    },
    {
        "state": "Jharkhand",
        "lat": 23.3441,
        "lng": 85.3096,
        "cities": [
            {"name": "Ranchi", "active": False, "hub_city": "Hyderabad", "areas": ["Lalpur", "Harmu", "Kanke Road"]},
            {"name": "Jamshedpur", "active": False, "hub_city": "Hyderabad", "areas": ["Bistupur", "Sakchi"]},
        ],
    },
    {
        "state": "Chhattisgarh",
        "lat": 21.2514,
        "lng": 81.6296,
        "cities": [
            {"name": "Raipur", "active": False, "hub_city": "Hyderabad", "areas": ["Shankar Nagar", "Civil Lines", "Pandri"]},
        ],
    },
    {
        "state": "Jammu & Kashmir",
        "lat": 34.0837,
        "lng": 74.7973,
        "cities": [
            {"name": "Srinagar", "active": False, "hub_city": "Delhi", "areas": ["Lal Chowk", "Rajbagh"]},
            {"name": "Jammu", "active": False, "hub_city": "Delhi", "areas": ["Gandhi Nagar", "Trikuta Nagar"]},
        ],
    },
    {
        "state": "Himachal Pradesh",
        "lat": 31.1048,
        "lng": 77.1734,
        "cities": [
            {"name": "Shimla", "active": False, "hub_city": "Delhi", "areas": ["Mall Road", "Chotta Shimla"]},
        ],
    },
]

# Dataset-enforced canonical allergens vs extended common global/Indian allergens (honest UI labeling!).
COMMON_ALLERGENS_CATALOG: dict[str, list[dict[str, Any]]] = {
    "dataset_enforced": [
        {"key": "dairy", "label": "Dairy", "hint": "Milk, paneer, ghee, butter, lactose"},
        {"key": "gluten", "label": "Gluten", "hint": "Wheat, maida, roti, naan, noodles"},
        {"key": "soy", "label": "Soy", "hint": "Soya sauce, tofu, Chinese sauces"},
        {"key": "peanut", "label": "Peanut", "hint": "Groundnut, moongfali, satay"},
        {"key": "tree_nut", "label": "Tree Nut", "hint": "Almond, cashew, walnut, pistachio"},
        {"key": "egg", "label": "Egg", "hint": "Eggs, anda, egg-washed dishes"},
        {"key": "shellfish", "label": "Shellfish", "hint": "Prawn, shrimp, crab, lobster"},
    ],
    "extended_advisory": [
        {"key": "sesame", "label": "Sesame (Til)", "maps_to": None},
        {"key": "mustard", "label": "Mustard (Rai/Sarson)", "maps_to": None},
        {"key": "fish", "label": "Fish", "maps_to": None},
        {"key": "sulfites", "label": "Sulfites", "maps_to": None},
        {"key": "corn", "label": "Corn / Maize", "maps_to": None},
        {"key": "celery", "label": "Celery", "maps_to": None},
        {"key": "coconut", "label": "Coconut", "maps_to": None},
        {"key": "molluscs", "label": "Molluscs (Squid/Clams)", "maps_to": None},
        {"key": "lactose", "label": "Lactose", "maps_to": "dairy"},
        {"key": "wheat", "label": "Wheat", "maps_to": "gluten"},
        {"key": "cashew", "label": "Cashew (Kaju)", "maps_to": "tree_nut"},
        {"key": "almond", "label": "Almond (Badam)", "maps_to": "tree_nut"},
        {"key": "prawn", "label": "Prawn / Shrimp", "maps_to": "shellfish"},
        {"key": "nuts", "label": "All Nuts (Peanut + Tree Nut)", "maps_to": "peanut,tree_nut"},
    ],
}


def nearest_active_city(state_name: str, city_name: str | None = None) -> str:
    """Resolve an Indian state/city to an active delivery hub city in the dataset."""
    if city_name and city_name in CITY_CENTERS:
        return city_name
    for entry in INDIAN_STATES:
        if entry["state"].lower() == state_name.lower():
            if city_name:
                for c in entry["cities"]:
                    if c["name"].lower() == city_name.lower() and c.get("hub_city"):
                        return str(c["hub_city"])
            best_city = min(
                CITY_CENTERS.items(),
                key=lambda kv: haversine_km(entry["lat"], entry["lng"], kv[1][0], kv[1][1]),
            )[0]
            return best_city
    return "Bengaluru"
