<DependencyInfo>
File: api/handler/web/adcopy_generation.py

### Dependencies (5)
Files imported by this file:
- api/common/config/setting.py
  - get_db_adcopy_key (line 14)
- api/common/error/exception.py
  - ServerError (line 23, 90, 101, 112, 123, ... (6 total))
- api/common/util/logger.py
  - setup_logger (line 10)
- api/core/adcopy_generation/generator.py
  - create_preset (line 96)
  - delete_preset (line 129)
  - generate_adcopy (line 20)
  - get_presets (line 107)
  - update_preset (line 118)
- api/core/adcopy_generation/schema.py
  - AdcopyData (line 76, 83)
  - AdcopyDataResponse (line 26, 87)
  - AdcopyRequest (line 17)
  - PresetListResponse (line 104, 109)

### Used By (2)
Files that import this file:
- api/test/test_adcopy_feedback.py
  - get_adcopy_data (line 106)
- api/router/web/adcopy_generation.py
  -  (line 6, 7, 8, 9, 10, ... (86 total))

</DependencyInfo>