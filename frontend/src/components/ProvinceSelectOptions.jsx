import { VIETNAM_PROVINCE_GROUPS, summarizeVehicleProvinces } from "../utils/provinces";

export default function ProvinceSelectOptions({
  includeAllOption = false,
  allLabel = "Tất cả 63 Tỉnh / Thành",
  vehiclesForActiveGroup = null,
}) {
  const activeProvinces = Array.isArray(vehiclesForActiveGroup)
    ? summarizeVehicleProvinces(vehiclesForActiveGroup)
    : [];

  return (
    <>
      {includeAllOption && <option value="">{allLabel}</option>}
      {activeProvinces.length > 0 && (
        <optgroup label="★ Khu vực đang có xe hoạt động">
          {activeProvinces.map((p) => (
            <option key={`active-${p.value}`} value={p.value}>
              {p.label} ({p.total} xe)
            </option>
          ))}
        </optgroup>
      )}
      {VIETNAM_PROVINCE_GROUPS.map((grp) => (
        <optgroup key={grp.group} label={grp.group}>
          {grp.items.map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </optgroup>
      ))}
    </>
  );
}
