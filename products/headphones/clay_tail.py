

# ---------- the clay picture: appended to scene.py, so the materials above stay as they are ----------
clay, clay_bsdf = new_material("Clay")
clay_bsdf.inputs["Base Color"].default_value = (0.50, 0.475, 0.45, 1.0)
clay_bsdf.inputs["Roughness"].default_value = 0.6
bpy.context.view_layer.material_override = clay
