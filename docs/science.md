# The Science

[← Back to Project Overview](../README.md) · [Results & Candidate Catalog](results.md) · [Process & Pipeline](process.md) · [Acronyms](acronyms.md)

> **Note on the Use of AI:** This work was conducted with the use of AI across literature synthesis, physical light-curve modeling, and documentation.

## 1. Failed Core-Collapse Supernovae & the Red Supergiant Problem

Archival *Hubble Space Telescope* pre-explosion imaging of nearby core-collapse supernovae shows an abrupt deficit of red supergiant (RSG) progenitors above $M_{\mathrm{ZAMS}} \approx 16.5\text{--}18\,M_\odot$ ($L \gtrsim 10^{5.1}\,L_\odot$), despite abundant RSGs up to $\sim 25\text{--}30\,M_\odot$ in local star-forming galaxies (Smartt 2009, 2015). One- and three-dimensional neutrino-radiation hydrodynamics simulations (O'Connor & Ott 2011; Sukhbold et al. 2016) link this deficit to high core compactness. When the neutrino-driven shock fails to revive, the stellar core and envelope collapse directly into a black hole (`failed core-collapse supernova`, or FccSN) and produce at most a faint recombination glow before vanishing (Nadezhin 1980; Lovegrove & Woosley 2013; Adams et al. 2017; De et al. 2026a,b).

## 2. Piecewise Achromatic Disappearance vs. Selective Dust Extinction

Following Murakawa et al. (`arXiv:2610.30276v1`, Eq. 2), a direct-collapse event in optical band $b$ transitions from a constant pre-collapse flux $F_{0,b}$ to a post-collapse floor $F_{0,b}(1 - f_{\mathrm{drop}})$ over start epoch $t_0$ and collapse duration $\Delta t > 0$:

$$F_b(t) = F_{0,b}\,\bigl[1 - f_{\mathrm{drop}}\,s(t;\,t_0,\,\Delta t)\bigr], \qquad s(t) = \mathrm{clip}\!\left(\frac{t - t_0}{\Delta t},\,0,\,1\right)$$

Because the star itself vanishes, the fractional flux loss $f_{\mathrm{drop}} = \Delta F_b / F_{0,b}$ is **achromatic** across optical passbands (`ugrizy`) and settles onto a flat floor near zero residual progenitor flux (save for any unresolved binary companion or host knot).

By contrast, episodic dust formation around R Coronae Borealis (RCB) carbon stars, luminous blue variables, or mass-losing red supergiants (such as Betelgeuse's 2019–2020 Great Dimming) attenuates starlight according to wavelength-dependent dust opacity $k_b(R_V) = A(\lambda_b) / A_V$:

$$F_b(t) = F_{0,b}\,\exp\!\bigl[-0.921034\,k_b(R_V)\,A_{V,\max}\,\phi(t)\bigr]$$

Using the Cardelli, Clayton & Mathis (1989) and O'Donnell (1994) extinction law across Rubin `ugrizy` ($\lambda_{\mathrm{eff}} = 0.367\text{--}0.971\,\mu\mathrm{m}$), translucent dust puffs produce selective blue-to-red reddening ($\Delta m_u > \Delta m_g > \Delta m_r > \Delta m_i > \Delta m_z > \Delta m_y$) and favor the dust model via $\Delta\mathrm{BIC}_{\mathrm{achrom-dust}} = \mathrm{BIC}_{\mathrm{achrom}} - \mathrm{BIC}_{\mathrm{dust}} > +6$. Optically thick ("gray") clumpy dust shells can appear nearly achromatic in the optical. Two additional Gaia DR4 and infrared checks break this degeneracy:
1. **Gaia DR4 XP Molecular Absorption:** Carbon-rich RCB and C-AGB dust factories exhibit simultaneous $\mathrm{C}_2$ Swan ($516.5\text{ nm}$) and red $\mathrm{CN}$ ($788\text{--}806\text{ nm}$) bands, whereas cool oxygen-rich RSGs/Miras show deep $\mathrm{TiO}$ ($705.4\text{ nm}$) bandheads.
2. **Mid-Infrared Re-radiation:** Newly condensed or pre-existing circumstellar dust reradiates absorbed UV/optical luminosity at $3\text{--}12\,\mu\mathrm{m}$ (`AllWISE` $W1, W2, W3$), whereas a star collapsing directly into a black hole fades bolometrically across both optical and mid-IR wavelengths.

## 3. Crowded-Field Deblending & Selection Biases

* **Crowding in the Magellanic Bars and Galactic Bulge (`arXiv:2612.04025v1`):** Standard Gaia sky-mapper gates saturate in dense star-forming bars. Gaia DR4's 2D Sky Mapper Service Interface Function (`SIF`, `gaiadr4.crowded_field_source`) acquires full 2D images and disentangles heavily blended stars in a dedicated reduction pipeline, adding over 50,000 newly resolved stars inside a single $1.4^\circ \times 0.2^\circ$ LMC bar strip and mapping sub-arcsecond neighbors in Baade's Window and Sagittarius I. Projecting these neighbors onto each cutout prevents unmodeled blends inside Rubin's $\sim 0.7''$ PSF from mimicking partial fades.
* **Bright-Star Saturation in Rubin LSST:** Single 30 s Rubin visits saturate near $r \approx 15.8\text{--}16.2\text{ mag}$. At $D_{\mathrm{LMC}} = 49.6\text{ kpc}$ ($\mu_0 = 18.48\text{ mag}$), unextinguished yellow/blue supergiants brighter than $M_G \lesssim -3.0$ approach single-visit saturation and create masked central pixels or negative difference-flux artifacts unless vetted by `pixelFlags_saturatedCenter` and multimodal cutout inspection (`gemini-decision-1`). Dust-reddened inner-disk supergiants and moderately extinguished Magellanic RSGs ($16.2 \lesssim G \lesssim 18.5$) lie inside Rubin's unsaturated high-SNR regime.
* **Long-Period Eclipsing Binaries, Stroboscopic Pulsators & the Pre-Template Blind Spot:** Disk-eclipsing giants ($\varepsilon$ Aurigae or VV Cephei analogs) can produce flat-bottomed, nearly gray optical fades lasting months to years. Our 12.5-year ZTF DR + NEOWISE-R archival analysis also identified a recurring Year-1 Rubin contaminant: dust-reddened fundamental-mode RR Lyrae (`RRab`, $P \approx 0.48\text{--}0.64\text{ d}$) omitted from `gaiadr4.vari_summary` behind low-latitude dust screens ($E(B-V) \sim 0.55\text{ mag}$). Foreground reddening shifts their apparent colors into the K-giant locus ($G_{\mathrm{BP}}-G_{\mathrm{RP}} \approx 1.16$), while sparse Rubin visits catch minimum-light phases against a maximum-light template (`diaObject 170446321154524441`, 4-harmonic $R^2 = 0.972$). Finally, because difference imaging measures `Science - Template = 0` when a progenitor collapsed *before* template construction, combining static `templateFlux - Gaia` comparisons with 10-year mid-IR (`NEOWISE-R`) bolometric survival checks closes pre-survey blind spots.
