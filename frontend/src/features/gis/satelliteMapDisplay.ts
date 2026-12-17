import type {
  SatelliteNDVIMapResponse,
} from "../../api/satellite";

const MAX_IMAGE_DIMENSION = 1024;

const MAX_BASE64_LENGTH = 6000000;

const PNG_SIGNATURE = [
  137, 80, 78, 71, 13, 10, 26, 10,
];

function validChecksum(
  value: unknown,
): value is string {
  return (
    typeof value === "string" &&
    /^[a-f0-9]{64}$/.test(value)
  );
}

export function validateNDVIMap(
  map: SatelliteNDVIMapResponse,
  acquisitionId: string,
  boundaryId: string,
  expectedManifestSha256: string | null,
): void {
  if (
    map.acquisition_id !== acquisitionId ||
    map.field_boundary_id !== boundaryId
  ) {
    throw new Error(
      "NDVI map acquisition or boundary mismatch.",
    );
  }

  if (
    map.image_format !== "image/png" ||
    map.display_crs !== "EPSG:3857" ||
    map.resampling !== "nearest" ||
    map.visualization_only !== true ||
    map.nodata_transparent !== true
  ) {
    throw new Error(
      "Unexpected NDVI visualization metadata.",
    );
  }

  if (
    !validChecksum(map.image_sha256) ||
    !validChecksum(expectedManifestSha256) ||
    map.source_manifest_sha256 !==
      expectedManifestSha256
  ) {
    throw new Error(
      "NDVI map provenance verification failed.",
    );
  }

  if (
    !Number.isInteger(map.width) ||
    !Number.isInteger(map.height) ||
    map.width < 1 ||
    map.height < 1 ||
    map.width > MAX_IMAGE_DIMENSION ||
    map.height > MAX_IMAGE_DIMENSION
  ) {
    throw new Error(
      "Invalid NDVI map dimensions.",
    );
  }

  const {
    west,
    south,
    east,
    north,
  } = map.bounds;

  if (
    ![west, south, east, north].every(
      Number.isFinite,
    ) ||
    west < -180 ||
    east > 180 ||
    south < -85.051129 ||
    north > 85.051129 ||
    west >= east ||
    south >= north
  ) {
    throw new Error(
      "Invalid NDVI map bounds.",
    );
  }

  if (
    typeof map.image_base64 !== "string" ||
    map.image_base64.length === 0 ||
    map.image_base64.length > MAX_BASE64_LENGTH ||
    map.image_base64.length % 4 !== 0 ||
    !/^[A-Za-z0-9+/]+={0,2}$/.test(
      map.image_base64,
    )
  ) {
    throw new Error(
      "Invalid encoded NDVI image.",
    );
  }

  if (
    !Array.isArray(map.legend) ||
    map.legend.length !== 7
  ) {
    throw new Error(
      "Invalid NDVI colour legend.",
    );
  }

  let expectedMinimum = -1;

  for (const entry of map.legend) {
    if (
      !Number.isFinite(entry.minimum) ||
      !Number.isFinite(entry.maximum) ||
      entry.minimum !== expectedMinimum ||
      entry.maximum <= entry.minimum ||
      entry.maximum > 1 ||
      !/^#[a-fA-F0-9]{6}$/.test(entry.color)
    ) {
      throw new Error(
        "Invalid NDVI colour class.",
      );
    }

    expectedMinimum = entry.maximum;
  }

  if (expectedMinimum !== 1) {
    throw new Error(
      "Incomplete NDVI colour scale.",
    );
  }
}

export async function createVerifiedNDVIImage(
  map: SatelliteNDVIMapResponse,
): Promise<Blob> {
  const binary = atob(
    map.image_base64,
  );

  const bytes = new Uint8Array(
    binary.length,
  );

  for (let index = 0; index < binary.length; index++) {
    bytes[index] = binary.charCodeAt(index);
  }

  if (
    bytes.length < 33 ||
    !PNG_SIGNATURE.every(
      (value, index) => bytes[index] === value,
    )
  ) {
    throw new Error(
      "Invalid PNG file signature.",
    );
  }

  const view = new DataView(
    bytes.buffer,
  );

  if (
    view.getUint32(8) !== 13 ||
    view.getUint32(12) !== 0x49484452 ||
    view.getUint32(16) !== map.width ||
    view.getUint32(20) !== map.height ||
    bytes[24] !== 8 ||
    bytes[25] !== 6
  ) {
    throw new Error(
      "PNG metadata does not match NDVI map metadata.",
    );
  }

  if (!globalThis.crypto?.subtle) {
    throw new Error(
      "Secure browser image verification is unavailable.",
    );
  }

  const digest =
    await globalThis.crypto.subtle.digest(
      "SHA-256",
      bytes.buffer,
    );

  const checksum = Array.from(
    new Uint8Array(digest),
    (value) => value.toString(16).padStart(2, "0"),
  ).join("");

  if (checksum !== map.image_sha256) {
    throw new Error(
      "NDVI image checksum verification failed.",
    );
  }

  return new Blob(
    [bytes.buffer],
    {
      type: "image/png",
    },
  );
}
