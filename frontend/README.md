# Scanora frontend

See the [project setup](../README.md#local-development) for installing and running the frontend with its API. The [architecture guide](../docs/architecture.md#frontend-responsibilities) maps the React modules and test locations.

The browser title is **Scanora - Understand your medical reports**. The header centers the Report Insight symbol above SCANORA. Browser icons use the symbol alone. The design guide lists the SVG master, raster variants, and cache-version references. [Brand mark](../DESIGN.md#brand-mark)

[HomeInformation.jsx](src/components/HomeInformation.jsx) provides the homepage navigation, How Scanora works, About Scanora, five expandable questions, and the footer. Overview, How it works, and About link to sections. Privacy opens the Data & Privacy dialog in [App.jsx](src/App.jsx). The same controls appear under Menu on small screens. The footer shows the current year and credits [Vishal](https://x.com/thevishal365) with LLMs.
