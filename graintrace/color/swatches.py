"""Turn the synthetic Lab readings into approximate monitor swatches."""

from math import isfinite


D65 = (0.95047, 1.0, 1.08883)
XYZ_TO_RGB = (
    (3.2404542, -1.5371385, -0.4985314),
    (-0.9692660, 1.8760108, 0.0415560),
    (0.0556434, -0.2040259, 1.0572252),
)


def inverse_response(value):
    threshold = 6 / 29
    if value > threshold:
        return value ** 3
    return 3 * threshold ** 2 * (value - 4 / 29)


def gamma(value):
    if value <= 0.0031308:
        return 12.92 * value
    return 1.055 * value ** (1 / 2.4) - 0.055


def transform(color):
    if len(color) != 3 or any(not isfinite(component) for component in color):
        raise ValueError("Swatch needs three finite color readings.")
    light, axis_a, axis_b = color
    middle = (light + 16) / 116
    response = (middle + axis_a / 500, middle, middle - axis_b / 200)
    xyz = tuple(inverse_response(value) * coefficient for value, coefficient in zip(response, D65))
    linear = tuple(sum(value * weight for value, weight in zip(xyz, row)) for row in XYZ_TO_RGB)
    clipped = any(value < -1e-6 or value > 1.000001 for value in linear)
    bytes_rgb = [round(255 * gamma(min(1, max(0, value)))) for value in linear]
    return {
        "rgb": bytes_rgb,
        "hex": "#" + "".join(f"{value:02x}" for value in bytes_rgb),
        "clipped": clipped,
    }


def compare_swatches(comparisons, target):
    return {
        "target": transform(target),
        "readings": {
            item["id"]: {
                "raw": transform(item["color"]),
                "adjusted": transform(item["corrected"]) if item["corrected"] is not None else None,
            }
            for item in comparisons
        },
    }
