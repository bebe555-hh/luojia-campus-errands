const browserErrors = {
  1: '浏览器没有位置权限。可在站点设置中允许定位，或使用地图选点。',
  2: '设备没有返回位置。可用 Edge 或 Chrome 打开本页重试，也可直接地图选点。',
  3: '设备定位超时。可用 Edge 或 Chrome 打开本页重试，也可直接地图选点。',
}

function getDevicePosition(geolocation, options) {
  return new Promise((resolve, reject) => {
    geolocation.getCurrentPosition(position => resolve(position.coords), reject, options)
  })
}

function usable({ longitude, latitude, accuracy }) {
  return [longitude, latitude, accuracy].every(Number.isFinite) && accuracy <= 200
}

export async function locateWithAmap(
  { secure = globalThis.isSecureContext, geolocation = globalThis.navigator?.geolocation } = {}
) {
  if (!secure || !geolocation) {
    throw new Error('当前页面无法访问设备定位。请使用地图选点。')
  }
  let coords
  try {
    coords = await getDevicePosition(geolocation, {
      enableHighAccuracy: false, maximumAge: 60000, timeout: 3500,
    })
  } catch (error) {
    if (error.code === 1) throw new Error(browserErrors[1])
  }
  if (!coords || !usable(coords)) {
    try {
      coords = await getDevicePosition(geolocation, {
        enableHighAccuracy: true, maximumAge: 0, timeout: 12000,
      })
    } catch (error) {
      throw new Error(browserErrors[error.code] || browserErrors[2])
    }
  }
  if (!usable(coords)) {
    throw new Error('定位精度不足。请在地图上点选你所在的位置。')
  }
  const { longitude, latitude, accuracy } = coords

  let response
  try {
    response = await fetch('/api/location/convert', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ gps: [longitude, latitude] }),
      signal: AbortSignal.timeout(8000),
    })
  } catch {
    throw new Error('已取得设备位置，但暂时连不上坐标转换服务。请重试或使用地图选点。')
  }
  const result = await response.json().catch(() => null)
  const point = result?.point
  if (!response.ok || !Array.isArray(point) || point.length !== 2 || !point.every(Number.isFinite)) {
    throw new Error(typeof result?.detail === 'string'
      ? result.detail
      : '已取得设备位置，但高德坐标转换失败。请重试或使用地图选点。')
  }
  return { point, accuracy: Math.round(accuracy) }
}
