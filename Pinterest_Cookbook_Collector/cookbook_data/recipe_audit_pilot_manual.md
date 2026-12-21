# Manual recipe audit pilot

Reviewed five recipes against the cached structured source and, where available, cached publisher page text. Cookbook text comes from the same JSON rendering used by the PDF builder. These are findings for review, not proof that recipes will work or are food-safe. No cookbook recipes were changed.

## High priority: Apple Cinnamon Crumb Muffins

Recipe ID: `d2ee9c307e672e36` | [Source](https://sallysbakingaddiction.com/apple-cinnamon-crumb-muffins/)

The cookbook ingredient list has lost the component headings. It lists 2/3 cup flour followed by 1 3/4 cups flour, two quantities each of brown sugar, granulated sugar and cinnamon, and two quantities of vanilla. The directions say to mix ingredients for the topping, then the batter, and finally the icing, but don't specify which amounts belong in each. The source separates the ingredients into topping, muffin and icing components; without those labels the recipe is difficult to follow and ingredients can be added to the wrong mixture.

**Action:** Restore the original component headings and verify their placement in the PDF. The ingredient amounts, 425 F to 350 F oven change, baking time and 14-muffin yield otherwise agree with the extracted source. Source says to avoid overmixing the crumb topping; the cookbook preserves the instruction to mix gently and leave large crumbs.

The source also labels the vanilla icing optional, but the cookbook directions present it as required. Restore the optional label with the icing heading.

## Low priority: Homemade Lemonade

Recipe ID: `8aa73967fd40ab21` | [Source](https://sugarspunrun.com/homemade-lemonade-recipe/)

The source ingredient has a footnote marker: “fresh-squeezed lemon juice¹”; the cookbook prints “fresh-squeezed lemon juice1” without the corresponding note. The source note recommends fresh juice but says bottled juice can work. The stray digit could be mistaken for part of the ingredient.

**Action:** Remove the orphaned marker or include the note. Water, sugar, lemon juice, cooling step and yield match the source. The source's 15-minute total is also reproduced, although its directions include 10 minutes of cooling after the syrup is made; the total may overlap with other preparation and should be treated as an estimate.

## Source evidence incomplete: Skillet Almond Shortbread

Recipe ID: `8f9e602ab1b50005` | [Source](https://www.foodnetwork.com/recipes/trisha-yearwood/skillet-almond-shortbread-recipe-2102435)

The cached page text is unavailable. The saved structured recipe agrees with the cookbook on ingredients, the divided sugar, 10-inch skillet, 350 F oven, approximately 35-minute bake, cooling and 10 servings. This comparison cannot check whether the original page contains omitted notes or conflicting details.

**Action:** Check the original page or recover its saved text before marking the recipe reviewed.

## Source evidence incomplete: Maple-Rosemary Grilled Chicken

Recipe ID: `8386db98229c63ac` | [Source](https://damndelicious.net/2018/06/24/maple-rosemary-grilled-chicken/)

The cached page text is unavailable. The saved structured recipe and cookbook agree on the marinade quantities, 30-minute to overnight marination, discarding the marinade, 165 F internal temperature, approximately 10-minute grilling time and six servings. The cookbook explicitly says to marinate in the refrigerator; the structured source does not specify a location.

**Action:** Compare with the original page for missing notes. Treat the 10-minute cooking time as approximate and follow the stated internal temperature.

## No material difference found in the compared recipe: Apple Pie

Recipe ID: `2c490efd0b2ef27d` | [Source](https://www.livewellbakeoften.com/classic-apple-pie/)

The listed quantities, 9-inch pie plate, 15–20 minute filling rest, two oven temperatures, 20-minute first bake and 35–40 minute second bake, and eight-slice yield agree with the cached source. The cookbook retains the instructions to leave excess filling juice behind, vent a full top crust, and cool completely.

The source's 55-minute cook time is at the low end of its 55–60 minute baking directions; the cookbook reproduces both. No change proposed from this comparison.

## Pilot limitations

The sample was selected manually to include different recipe types and missing-source cases; it is not statistically representative. The checks used cached extracted publisher data and page text, not full original HTML. Source pages can have changed since collection. Findings are review prompts; an absence of findings is not certification.
