# Words that give away what a payment was for. They match whole words only, and if
# several match the longest wins, so UBER EATS beats UBER

SPENDING_KEYWORDS = {
    "Groceries": ["WOOLWORTHS", "COUNTDOWN", "PAK N SAVE", "PAKNSAVE", "NEW WORLD", "FOUR SQUARE", "FRESH CHOICE",
                  "FRESHCHOICE", "SUPERMARKET", "SUPERETTE", "GROCER", "BUTCHER", "BUTCHERY", "DAIRY", "CONVENIENCE",
                  "MART", "MINI MART", "MINIMART", "FOOD MART", "FOODMART", "FRUIT", "VEGE", "VEGETABLES"],
    "Eating out": ["UBER EATS", "DOORDASH", "DELIVEREASY", "CAFE", "COFFEE", "ESPRESSO", "RESTAURANT", "BAKERY", "PIZZA",
                   "BURGER", "KEBAB", "KEBABS", "SUSHI", "KATSU", "NOODLE", "NOODLES", "TAKEAWAY", "TAKEAWAYS", "DELI",
                   "YOGHURT", "ICE CREAM", "DONUT", "VENDING", "MCDONALDS", "KFC", "SUBWAY", "NANDOS", "DOMINOS",
                   "BURGERS", "DUMPLING", "DUMPLINGS", "RAMEN", "PHO", "BBQ", "GRILL", "BISTRO", "EATERY", "DINER",
                   "BAR", "FRIED CHICKEN", "FISH AND CHIPS", "FISH N CHIPS", "FISH & CHIPS", "CHIPPY", "BUBBLE TEA",
                   "BOBA", "GELATO"],
    "Transport": ["AUCKLAND TRANSPORT", "TRANSPORT", "AT HOP", "METLINK", "SNAPPER", "TRAIN", "BUS", "TAXI", "UBER",
                  "PARKING", "CARPARK", "CAR PARK", "PETROL", "FUEL", "BP", "Z ENERGY", "MOBIL", "GULL", "CALTEX"],
    "Subscriptions": ["SPOTIFY", "NETFLIX", "DISNEY", "YOUTUBE", "ANTHROPIC", "CLAUDE", "OPENAI", "CHATGPT", "GROK",
                      "ADOBE", "PATREON", "GOOGLE ONE", "APPLE.COM/BILL", "NAME-CHEAP.COM", "NAMECHEAP"],
    "Bills": ["ELECTRICITY", "POWER", "GENESIS ENERGY", "CONTACT ENERGY", "MERCURY", "WATERCARE", "INTERNET", "SPARK",
              "ONE NZ", "VODAFONE", "2DEGREES", "SKINNY", "INSURANCE"],
    "Rent": ["RENT", "PROPERTY MANAGEMENT"],
    "Shopping": ["THE WAREHOUSE", "GOLF WAREHOUSE", "WAREHOUSE STATIONERY", "KMART", "FARMERS", "H&M", "COTTON ON",
                 "PB TECH", "JB HI-FI", "NOEL LEEMING", "MITRE 10", "BUNNINGS", "ETSY", "AMAZON", "TRADE ME", "TEMU",
                 "SHEIN", "ALIEXPRESS", "MIGHTY APE", "STATIONERY", "BOOKS", "CLOTHING", "FASHION", "APPAREL", "SHOES",
                 "BOUTIQUE", "HARDWARE", "ELECTRONICS", "TOYS"],
    "Entertainment": ["CINEMA", "CINEMAS", "HOYTS", "ARCADE", "MUSEUM", "BOWLING", "STEAM", "PLAYSTATION", "NINTENDO",
                      "XBOX", "TICKETMASTER", "TICKETEK"],
    "Health": ["PHARMACY", "CHEMIST", "CHEMIST WAREHOUSE", "DENTAL", "DENTIST", "DOCTOR", "MEDICAL", "PHYSIO",
               "CITYFITNESS", "LES MILLS", "GYM", "OPTOMETRIST", "SPECSAVERS"],
    "Other": ["OFFSHORESERVICEMARGINS"],
}

INCOME_KEYWORDS = {
    "Wages": ["WAGES", "SALARY", "PAYROLL"],
    "Allowance": ["ALLOWANCE", "STUDYLINK"],
    "Refunds": ["REFUND"],
}

# Shop words that also count when the bank runs them onto the name before (PARKSIDEDAIRY), or cuts
# them short at the end (CONVENIE). Only ones long and distinct enough not to turn up inside other words
JOINED = ["DAIRY", "SUPERETTE", "SUPERMARKET", "CONVENIENCE", "BUTCHER", "BUTCHERY", "GROCER", "BAKERY", "CAFE",
          "ESPRESSO", "RESTAURANT", "PIZZA", "BURGER", "BURGERS", "SUSHI", "KEBAB", "KEBABS", "TAKEAWAY", "TAKEAWAYS",
          "DUMPLINGS", "PHARMACY", "CHEMIST", "DENTAL", "MEDICAL", "PARKING", "CARPARK", "CINEMAS", "CLOTHING",
          "FASHION"]

# Card payments often end with the place, sometimes with no space before it
PLACES = ["AUCKLAND", "WELLINGTON", "CHRISTCHURCH", "HAMILTON", "TAURANGA", "DUNEDIN", "ALBANY", "PAPAKURA", "PENROSE",
          "STOCKHOLM"]
