/**
 * Danh mục đầy đủ 63 Tỉnh / Thành phố Việt Nam (chia theo 7 vùng địa lý)
 * dùng thống nhất cho: Tìm kiếm xe, Đăng ký xe (Chủ xe & Admin), Bộ lọc Quản trị, Lịch xe & Thống kê Khu vực.
 */

export const VIETNAM_PROVINCE_GROUPS = [
  {
    group: "Thành phố trực thuộc Trung ương",
    items: [
      { value: "TP.HCM", label: "TP. Hồ Chí Minh" },
      { value: "Hà Nội", label: "TP. Hà Nội" },
      { value: "Đà Nẵng", label: "TP. Đà Nẵng" },
      { value: "Hải Phòng", label: "TP. Hải Phòng" },
      { value: "Cần Thơ", label: "TP. Cần Thơ" },
      { value: "Huế", label: "TP. Huế" },
    ],
  },
  {
    group: "Đông Nam Bộ",
    items: [
      { value: "Bình Dương", label: "Bình Dương" },
      { value: "Đồng Nai", label: "Đồng Nai" },
      { value: "Bà Rịa - Vũng Tàu", label: "Bà Rịa - Vũng Tàu" },
      { value: "Bình Phước", label: "Bình Phước" },
      { value: "Tây Ninh", label: "Tây Ninh" },
    ],
  },
  {
    group: "Tây Nguyên",
    items: [
      { value: "Đắk Lắk", label: "Đắk Lắk" },
      { value: "Đắk Nông", label: "Đắk Nông" },
      { value: "Gia Lai", label: "Gia Lai" },
      { value: "Kon Tum", label: "Kon Tum" },
      { value: "Lâm Đồng", label: "Lâm Đồng" },
    ],
  },
  {
    group: "Đồng bằng sông Cửu Long",
    items: [
      { value: "An Giang", label: "An Giang" },
      { value: "Bạc Liêu", label: "Bạc Liêu" },
      { value: "Bến Tre", label: "Bến Tre" },
      { value: "Cà Mau", label: "Cà Mau" },
      { value: "Đồng Tháp", label: "Đồng Tháp" },
      { value: "Hậu Giang", label: "Hậu Giang" },
      { value: "Kiên Giang", label: "Kiên Giang" },
      { value: "Long An", label: "Long An" },
      { value: "Sóc Trăng", label: "Sóc Trăng" },
      { value: "Tiền Giang", label: "Tiền Giang" },
      { value: "Trà Vinh", label: "Trà Vinh" },
      { value: "Vĩnh Long", label: "Vĩnh Long" },
    ],
  },
  {
    group: "Bắc Trung Bộ & Duyên hải miền Trung",
    items: [
      { value: "Thanh Hóa", label: "Thanh Hóa" },
      { value: "Nghệ An", label: "Nghệ An" },
      { value: "Hà Tĩnh", label: "Hà Tĩnh" },
      { value: "Quảng Bình", label: "Quảng Bình" },
      { value: "Quảng Trị", label: "Quảng Trị" },
      { value: "Quảng Nam", label: "Quảng Nam" },
      { value: "Quảng Ngãi", label: "Quảng Ngãi" },
      { value: "Bình Định", label: "Bình Định" },
      { value: "Phú Yên", label: "Phú Yên" },
      { value: "Khánh Hòa", label: "Khánh Hòa" },
      { value: "Ninh Thuận", label: "Ninh Thuận" },
      { value: "Bình Thuận", label: "Bình Thuận" },
    ],
  },
  {
    group: "Đồng bằng sông Hồng",
    items: [
      { value: "Bắc Ninh", label: "Bắc Ninh" },
      { value: "Hà Nam", label: "Hà Nam" },
      { value: "Hải Dương", label: "Hải Dương" },
      { value: "Hưng Yên", label: "Hưng Yên" },
      { value: "Nam Định", label: "Nam Định" },
      { value: "Ninh Bình", label: "Ninh Bình" },
      { value: "Quảng Ninh", label: "Quảng Ninh" },
      { value: "Thái Bình", label: "Thái Bình" },
      { value: "Vĩnh Phúc", label: "Vĩnh Phúc" },
    ],
  },
  {
    group: "Trung du & Miền núi phía Bắc",
    items: [
      { value: "Bắc Giang", label: "Bắc Giang" },
      { value: "Bắc Kạn", label: "Bắc Kạn" },
      { value: "Cao Bằng", label: "Cao Bằng" },
      { value: "Điện Biên", label: "Điện Biên" },
      { value: "Hà Giang", label: "Hà Giang" },
      { value: "Hòa Bình", label: "Hòa Bình" },
      { value: "Lai Châu", label: "Lai Châu" },
      { value: "Lạng Sơn", label: "Lạng Sơn" },
      { value: "Lào Cai", label: "Lào Cai" },
      { value: "Phú Thọ", label: "Phú Thọ" },
      { value: "Sơn La", label: "Sơn La" },
      { value: "Thái Nguyên", label: "Thái Nguyên" },
      { value: "Tuyên Quang", label: "Tuyên Quang" },
      { value: "Yên Bái", label: "Yên Bái" },
    ],
  },
];

export const VIETNAM_PROVINCES = VIETNAM_PROVINCE_GROUPS.flatMap((g) => g.items);

const ALIAS_TO_CANONICAL = {
  "tp.hcm": "TP.HCM",
  "tphcm": "TP.HCM",
  "tp hcm": "TP.HCM",
  "tp. hồ chí minh": "TP.HCM",
  "tp hồ chí minh": "TP.HCM",
  "thành phố hồ chí minh": "TP.HCM",
  "hồ chí minh": "TP.HCM",
  "sài gòn": "TP.HCM",
  "tp. hà nội": "Hà Nội",
  "thành phố hà nội": "Hà Nội",
  "hà nội": "Hà Nội",
  "tp. đà nẵng": "Đà Nẵng",
  "thành phố đà nẵng": "Đà Nẵng",
  "đà nẵng": "Đà Nẵng",
  "tp. hải phòng": "Hải Phòng",
  "thành phố hải phòng": "Hải Phòng",
  "hải phòng": "Hải Phòng",
  "tp. cần thơ": "Cần Thơ",
  "thành phố cần thơ": "Cần Thơ",
  "cần thơ": "Cần Thơ",
  "thừa thiên huế": "Huế",
  "tp. huế": "Huế",
  "thành phố huế": "Huế",
  "huế": "Huế",
  "đăk nông": "Đắk Nông",
  "dak nong": "Đắk Nông",
  "đăk lăk": "Đắk Lắk",
  "dak lak": "Đắk Lắk",
  "bà rịa vũng tàu": "Bà Rịa - Vũng Tàu",
  "vũng tàu": "Bà Rịa - Vũng Tàu",
};

const LABEL_BY_VALUE = Object.fromEntries(
  VIETNAM_PROVINCES.map((p) => [p.value, p.label])
);

export function canonicalProvinceValue(raw) {
  if (!raw) return "";
  const trimmed = String(raw).trim();
  const hit = ALIAS_TO_CANONICAL[trimmed.toLowerCase()];
  return hit || trimmed;
}

export function formatProvinceLabel(raw) {
  const canon = canonicalProvinceValue(raw);
  return LABEL_BY_VALUE[canon] || canon || "Chưa cập nhật";
}

export function matchesProvince(vehicleCity, selectedCity) {
  if (!selectedCity) return true;
  if (!vehicleCity) return false;
  return (
    canonicalProvinceValue(vehicleCity).toLowerCase() ===
    canonicalProvinceValue(selectedCity).toLowerCase()
  );
}

/**
 * Thống kê danh sách tỉnh/thành thực tế đang có xe trong mảng `vehicles` (sắp xếp giảm dần theo số xe).
 */
export function summarizeVehicleProvinces(vehicles = []) {
  const counts = new Map();
  for (const v of vehicles) {
    const canon = canonicalProvinceValue(v?.location_city || "TP.HCM");
    if (!counts.has(canon)) {
      counts.set(canon, { value: canon, label: formatProvinceLabel(canon), total: 0, avail: 0 });
    }
    const item = counts.get(canon);
    item.total += 1;
    if (v?.status === "AVAILABLE" && (!v.listing_status || v.listing_status === "APPROVED")) {
      item.avail += 1;
    }
  }
  return Array.from(counts.values()).sort(
    (a, b) => b.total - a.total || a.label.localeCompare(b.label, "vi")
  );
}
