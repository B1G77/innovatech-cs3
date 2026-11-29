-- Fluent Bit filter: hides the local part of every e-mail address before a record leaves the
-- cluster (GDPR data minimisation, NFR-06). "test-hr@innovatech.test" becomes "***@innovatech.test":
-- the domain stays, so an admin can still tell internal from external addresses.
-- It walks every string in the record, nested ones included, because an address can sit in the
-- log line, in a merged JSON field or in the journal MESSAGE field.

local plain = "[%w%.%+%-_]+@([%w%-]+%.[%w%.%-]+)"      -- user@domain.tld
local encoded = "[%w%.%+%-_]+%%40([%w%-]+%.[%w%.%-]+)"  -- user%40domain.tld, as in URLs and query strings

local function mask(value)
  if type(value) == "string" then
    value = value:gsub(plain, "***@%1")
    value = value:gsub(encoded, "***%%40%1")
    return value
  elseif type(value) == "table" then
    for key, item in pairs(value) do
      value[key] = mask(item)
    end
  end
  return value
end

function mask_emails(tag, timestamp, record)
  return 2, timestamp, mask(record) -- 2: record changed, original timestamp kept
end
