txt2img_prompt_example = """
# [Full Image Generation Prompt Examples]
"A premium skincare product on a marble background, soft natural lighting, water droplets, luxury branding, minimal design, high resolution",
"A modern smartwatch displayed on a geometric pedestal, vibrant background, product highlight, studio lighting, for e-commerce",
"A beautifully plated gourmet dish on a rustic wooden table, top-down view, appetizing, for restaurant advertisement",
"A group of diverse people smiling and using a tech gadget, bright office environment, teamwork, brand promotion",
"A refreshing beverage can with splashing water and ice cubes, dynamic composition, summer vibe, high detail, commercial photography",
"A pair of running shoes in motion, dust flying, energetic, urban background, for sports brand campaign",
"""

img2img_prompt_example = """
# [Partial Image Edit / Background Change Prompt Examples]
"Keep the product and lighting unchanged, but change only the background to a modern office environment, for a business campaign",
"Preserve the model’s pose and outfit, but update the background to a beach scene, summer mood",
"Maintain the original product details, but change the color of the packaging from white to black",
"Keep all elements the same, but replace the text on the label with 'NEW ARRIVAL'",
"Keep the smartphone and hand unchanged, but update the app screen to show a new promotion banner",
"Maintain the car and lighting, but change the background from city to mountain road"
"""

multi_image_to_image_prompt_example = """
# [Multi-Image to Image Prompt Examples]
"Combine the product from the first image and the background from the second image, keeping both elements clear and natural for a marketing campaign.",
"Merge the group of people from image one with the office setting from image two, ensuring a cohesive and professional look suitable for a brand promotion.",
"Use the food plating style from the first image and the festive decorations from the second image to create a holiday-themed restaurant advertisement.",
"Integrate the model’s pose and outfit from image one with the beach background from image two, maintaining a summer lifestyle mood.",
"Showcase the car from the first image on the mountain road from the second image, preserving lighting and perspective for an automotive ad.",
"Combine the product arrangement from image one with the typography style from image two, ensuring the text is clear, legible, and matches the requested wording only if specified."
"""

flux_prompt_template = """
# FLUX Kontext Prompt Guidance

## 1. E-commerce Product Visualization
### Use Case: Product Lifestyle Shots
- **Input**: Studio product photo
- **Prompt**: "Preserve product details, lighting, and quality while changing only the background to [context]"
- **Benefit**: Eliminates need for separate photoshoots

## 2. Marketing Asset Localization
### Use Case: Regional Ad Adaptation
- **Input**: Existing ad creative
- **Prompt**: "Keep all design elements, colors, and layout intact while only updating [element] to [new version]"
- **Benefit**: Rapid localization without redesign

## 3. Brand Character Consistency
### Use Case: Mascot Placement
- **Input**: Character reference image
- **Prompt**: "Maintain character's appearance, proportions, and style while only changing the background to [new scene]"
- **Benefit**: Consistent character representation across contexts

## 4. Design Visualization
### Use Case: Interior/Architectural Variations
- **Input**: Design render
- **Prompt**: "Keep overall structure, materials, and lighting while only modifying [element] to [new version]"
- **Benefit**: Instant design iteration without re-rendering

## 5. Product Variation
### Use Case: Color/Finish Changes
- **Input**: Product photo
- **Prompt**: "Preserve product shape, details, and lighting while only changing the [color/finish]"
- **Benefit**: Rapid product variation visualization

## 6. Character Consistency
### Use Case: Subject Placement
- **Input**: Character reference
- **Prompt**: "Maintain character's appearance and style while only changing the environment to [new context]"
- **Benefit**: Consistent character representation

## 7. Style Transformation
### Use Case: Artistic Conversion
- **Input**: Source image
- **Prompt**: "Keep original composition and subject details while only applying [style] to the overall look"
- **Benefit**: Instant artistic style application

## 8. Text Modification
### Use Case: Typography Changes
- **Input**: Text-containing image
- **Prompt**: "Preserve all visual elements and layout while only updating the text content to [new version]"
- **Benefit**: Seamless text updates

## Prompt Structure Guidelines
1. **Preservation**: List all elements to keep unchanged
2. **Change**: Specify exactly what should be modified
3. **Context**: Define the new environment/context
4. **Consistency**: Ensure lighting and style coherence
5. **Quality**: Maintain original resolution and details

## Best Practices
- Clearly specify what should remain unchanged
- Be explicit about what elements can be modified
- Maintain original lighting conditions
- Preserve image quality and resolution
- Keep original proportions and composition
"""


midjourney_prompt_example = """"Hyper realistic. A couple is running in a field of daisies, their backs turned to the viewer. --stylize 200 --ar 1:1 --v 6.1",
"A sophisticated man wearing a flamboyant peacock suit, featuring rich blues, greens, and golds, with intricate patterns and feather-like embellishments. He is standing in a luxurious palace, surrounded by opulent decor such as grand chandeliers, ornate golden mirrors, and rich tapestries. The palace setting complements the dramatic and elegant style of the suit, emphasizing a high-fashion or theatrical vibe --stylize 200 --ar 1:1 --v 6.1"
"Kitchen scene ice grinder, ice cubes, beverages, bright pictures 4K OC, real shots, photography --stylize 200 --ar 1:1 --v 6.1",
"beautiful mila kunis with over the knee heeled boots walking, out of focus background --stylize 200 --ar 1:1 --v 6.1",
"Front and back views of a white T shrit mockup, mockup, white background studio, 15mm lens, canon EOS R, ultra detailed, 3D design, Depth-of-Field, DOF, Tilt-Blur, 32k, Super-Resolution, Megapixel, Pro-Photo-RGB, Backlight, Dramatic-Lighting --stylize 200 --ar 1:1 --v 6.1",
"an asian girl drinking water with a backpack in forest, in the style of light beige and magenta, studyplace, beijing east village,Bright Natural Sunlight , nikon d850, solarizing master, engineering/construction and design, multi-layered --stylize 200 --ar 1:1 --v 6.1",
"Frame mockup, ISO A paper size. Living room poster mockup. Interior mockup with house background. Modern interior design. 3D render --stylize 200 --ar 1:1 --v 6.1",
"empty black frame , living room, beige colors, no shadows --stylize 200 --ar 1:1 --v 6.1",
"A bottle of eau de toilette lies on a table with a small brass ornament in the style of female figure, bugcore, light gray and white, love and romance, luxury, high key color palette, iconic --stylize 200 --ar 1:1 --v 6.1",
"Illustrations depicting diverse hands united --stylize 200 --ar 1:1 --v 6.1",
"Glass bottle with milk mokap, on the table, plain background, many background, banner --stylize 200 --ar 1:1 --v 6.1",
"A full-length picture of a clean and minimalist living space with a small sofa, a floor lamp, and neon lights. The composition should highlight the simplicity and elegance of the room. The small sofa should have a sleek and minimalistic design, with clean lines and a neutral color palette, creating a comfortable seating area. The floor lamp should have a minimalist aesthetic, with a slim and unobtrusive design, providing soft and warm illumination to the space. The neon lights should be strategically placed to add a subtle pop of color and create a contemporary ambiance. They can be positioned along the walls, behind or underneath the sofa, or integrated into decorative elements. The photo should capture the seamless integration of the small sofa, the well-lit space, and the subtle glow of the neon lights, showcasing the balance between simplicity, cleanliness, lighting, and a modern atmosphere. Use a high-resolution camera to ensure the image is both captivating and finely detailed, capturing the essence of the clean and minimalist living space with precision very realistic, no cartoon, no blurring, very detail, super HD, beautiful --stylize 200 --ar 1:1 --v 6.1",
"""
