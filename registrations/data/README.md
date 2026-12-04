# Indian location directory

`indian_locations.json` combines:

- Current State/UT and district names from the Government of India's [IGOD district directory](https://igod.gov.in/sg/district/states), distributed in the [Indian-state-district-json dataset](https://github.com/KTBsomen/Indian-state-district-json/tree/eca3f1febe35c7c5fc4c3c9bc78e3438529e4c80).
- Head Office and Post Office locality names from the All India Pincode Directory, published by the Ministry of Communications, Department of Posts through [data.gov.in](https://api.data.gov.in), distributed in the [India-Address dataset](https://github.com/sahilatahar/India-Address/tree/d7532623512705f78ef81f6ce7b0cc62f24af292/data).

Both upstream datasets are MIT-licensed; their notices are included in `LICENSE.indian-district-data` and `LICENSE.india-address-data`. Postal locality names are grouped under current district names using known district renames. Kozhikode municipality and town names absent from the postal directory are supplemented. Common spelling variants are resolved by the search API.
