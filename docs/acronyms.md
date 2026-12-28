# Acronyms & Glossary

[← Back to Project Overview](../README.md) · [Results & Candidate Catalog](results.md) · [Process & Pipeline](process.md) · [The Science](science.md)

---

This page lists the astronomy, survey, instrumentation, statistical, and software acronyms used across this repository, its documentation, and Papers 1 and 2, sorted alphabetically.

| Acronym | Spelled Out | Brief Description |
| :--- | :--- | :--- |
| **2MASS** | Two Micron All Sky Survey | All-sky $J, H, K_s$ ($1.25, 1.65, 2.16\,\mu\mathrm{m}$) near-infrared baseline survey (1997–2001) used alongside Gaia DR4 to test 25-year progenitor survival in Roman WFI `F213` imaging. |
| **AAS** | American Astronomical Society | Professional astronomy organization that publishes *ApJ*, *AJ*, and *RNAAS* and maintains the AASTeX manuscript format. |
| **AASTeX** | American Astronomical Society TeX | LaTeX document class (`aastex631`) used to typeset Papers 1 and 2 for journal and arXiv submission. |
| **AB** | Absolute Bolometric (Oke & Gunn AB Magnitude System) | Standardized photometric magnitude system tied to physical spectral flux density ($3,631\,\mathrm{Jy}$ at $m_{\mathrm{AB}} = 0$), used for Rubin, ZTF, and Gaia synthetic photometry. |
| **ADQL** | Astronomical Data Query Language | SQL-like query language used by Virtual Observatory TAP archives such as the ESA Gaia Archive and ARI Heidelberg mirror. |
| **AGB** | Asymptotic Giant Branch | Late evolutionary phase of intermediate-mass stars characterized by high luminosity, long-period pulsations, and dusty mass loss that can mimic fading supergiants. |
| **AGN** | Active Galactic Nucleus | Luminous accreting supermassive black hole at a galaxy center, screened out as an impostor. |
| **AllWISE** | All-Sky WISE Data Release | Combined 2010 cryogenic and post-cryogenic WISE full-sky imaging and catalog used as the 2010 baseline for our 14-year `unWISE` difference sweep. |
| **ARI** | Astronomisches Rechen-Institut (Heidelberg) | German astronomical institute hosting a live `gaiadr4` TAP mirror used as automatic failover when ESA's synchronous queue saturates. |
| **AWS** | Amazon Web Services | Cloud infrastructure hosting the public Open Data bucket (`s3://stpubdata`) serving Roman Space Telescope WCS and Level-4 catalog products with zero egress cost. |
| **BIC** | Bayesian Information Criterion | Statistical model-selection score that balances fit quality against parameter count; used to compare achromatic collapse, dust extinction, eclipse, and pulsation models. |
| **BP / RP** | Blue Photometer / Red Photometer | Gaia's low-resolution blue ($330$--$680\,\mathrm{nm}$) and red ($640$--$1050\,\mathrm{nm}$) prism photometers providing $G_{\mathrm{BP}} - G_{\mathrm{RP}}$ colors and XP spectra. |
| **CCM89** | Cardelli, Clayton, & Mathis (1989) | Empirical interstellar dust extinction law (updated in the optical by O'Donnell 1994, `O94`) used via `dust-extinction` to test selective optical reddening. |
| **CDS** | Centre de Données astronomiques de Strasbourg | Astronomical data center that operates VizieR and defines the Machine-Readable Table (MRT) standard used for Paper 1's candidate catalog. |
| **CLI** | Command-Line Interface | Terminal command suite (`failed-sne`) exposing each reproducible extraction, modeling, auditing, and plotting stage. |
| **CMD** | Color–Magnitude Diagram | Scatter plot of stellar color ($G_{\mathrm{BP}} - G_{\mathrm{RP}}$) against absolute magnitude ($M_{G,0}$) used to isolate luminous evolved supergiants. |
| **CN** | Cyanogen Radical | Molecular absorption band near $788$--$806\,\mathrm{nm}$ measured alongside $\mathrm{C}_2$ Swan bands in Gaia XP spectra to distinguish carbon-rich RCB stars from normal K giants. |
| **CRN** | Common Random Numbers | Variance-reduction technique in Monte Carlo injection-recovery that reuses matched random draws across grid cells to sharpen completeness comparisons. |
| **DCR** | Differential Chromatic Refraction | Wavelength-dependent atmospheric bending of starlight that shifts blue and red centroids slightly on the sky, producing false difference-image dipoles. |
| **DECam** | Dark Energy Camera | Wide-field optical imager on the 4\,m Blanco telescope at CTIO whose archival exposures are queried via NOIRLab NSC DR2. |
| **DPAC** | Data Processing and Analysis Consortium | European consortium responsible for calibrating and producing the ESA Gaia data releases. |
| **DPI** | Dots Per Inch | Raster resolution metric for exported publication figures. |
| **DR** | Data Release | Numbered public data release of a sky survey (e.g., Gaia DR3/DR4, Pan-STARRS DR1). |
| **DR1 / DR2 / DR3 / DR4** | Data Release 1 / 2 / 3 / 4 | Numbered public data releases from Gaia, ZTF, Rubin, or NOIRLab surveys; this project centers on ESA Gaia DR4 (66-month baseline). |
| **EB** | Eclipsing Binary | Pair of orbiting stars whose mutual eclipses produce periodic optical dips that must be separated from one-way failed-supernova fades. |
| **ECDFS** | Extended Chandra Deep Field-South | Well-studied Southern extragalactic Deep Drilling Field monitored inside Rubin LSST's active Year-1 footprint. |
| **EDFS** | Euclid Deep Field South | Southern Deep Drilling Field monitored by both Euclid and Rubin LSST Year-1 alerts. |
| **ELAIS** | European Large Area ISO Survey | Deep multi-wavelength extragalactic survey field (e.g., ELAIS-N1). |
| **ELAIS-S1** | European Large Area ISO Survey South 1 | Southern Deep Drilling Field included in Rubin LSST's Year-1 alert coverage. |
| **ESA** | European Space Agency | Intergovernmental space organization operating the Gaia mission and its primary TAP archive. |
| **FccSN (FccSNe)** | Failed Core-Collapse Supernova(e) | Core collapse of a massive star directly into a stellar-mass black hole without a luminous supernova explosion, causing the progenitor to vanish. |
| **FITS** | Flexible Image Transport System | Standard astronomical file format used for Fink Rubin cutouts and NERSC `unWISE` co-add images. |
| **FLAME** | Final Luminosity Age Mass Estimator | Gaia Apsis astrophysical module that infers stellar luminosity, radius, and mass from Gaia photometry and parallax. |
| **FoV** | Field of View | Angular sky area imaged in a single telescope exposure or spacecraft transit. |
| **FWHM** | Full Width at Half Maximum | Angular diameter of a telescope point-spread function at half its peak intensity (e.g., $\sim 6''$ for WISE vs. $\sim 0.11''/\mathrm{pix}$ sampling for Roman WFI). |
| **GSP** | Gaia Stellar Parameters (`gspphot`) | Gaia DR3/DR4 astrophysical parameter pipeline estimating effective temperature and extinction. |
| **GSP-Phot** | General Stellar Parametrizer from Photometry | Gaia Apsis pipeline that estimates effective temperature, surface gravity, extinction, and absolute magnitude from BP/RP spectra and parallax. |
| **GSPC** | Gaia Synthetic Photometry Catalogue | Gaia catalog (`synthetic_photometry_gspc`) of synthetic `ugriz` AB magnitudes derived from XP spectra, used to calibrate pre-template Rubin comparisons. |
| **HEALPix** | Hierarchical Equal Area isoLatitude Pixelation | Equal-area spherical sky tiling scheme; Pitt-Google BigQuery clusters Rubin alerts by nested `healpix9` (`nside=512`) pixels. |
| **ICRS** | International Celestial Reference System | Standard equatorial coordinate system (Right Ascension and Declination) used by Gaia, Rubin, ZTF, and `unWISE`. |
| **IIP** | Type II-Plateau Supernova | Core-collapse supernova of a red supergiant showing a ~100-day optical plateau. |
| **IPAC** | Infrared Processing and Analysis Center | NASA/Caltech science and data center hosting IRSA, WISE/NEOWISE, and ZTF archives. |
| **IR** | Infrared | Wavelength regime longer than optical red light; mid-IR ($3.4$ and $4.6\,\mu\mathrm{m}$) penetrates circumstellar dust to test bolometric disappearance. |
| **IRSA** | NASA/IPAC Infrared Science Archive | Public archive serving AllWISE, NEOWISE-R Gator tables, and ZTF Data Release light curves. |
| **JWST** | James Webb Space Telescope | NASA/ESA/CSA infrared space observatory whose late-time observations of N6946-BH1 constrain dust-obscured survival versus fallback accretion. |
| **LBT** | Large Binocular Telescope | Twin 8.4\,m optical telescope in Arizona that conducted the 11-year survey for disappearing massive stars across 27 nearby galaxies. |
| **LBV** | Luminous Blue Variable | Extremely luminous, unstable massive star prone to giant eruptions and episodic dust formation that can brighten or dim strongly in the infrared. |
| **LG** | Local Group | Gravitationally bound galaxy group containing the Milky Way, M31, M33, the LMC, and the SMC. |
| **LMC** | Large Magellanic Cloud | Largest Milky Way satellite galaxy ($D = 49.6\,\mathrm{kpc}$), monitored via our 4,746-star Gaia DR4 watchlist and 14-year `unWISE` sweep. |
| **LPV** | Long-Period Variable | Evolved giant or supergiant (such as a Mira or semi-regular star) pulsating over tens to hundreds of days. |
| **LSST** | Legacy Survey of Space and Time | Ten-year wide-field Southern-sky time-domain survey conducted by the Vera C. Rubin Observatory. |
| **MAD** | Median Absolute Deviation | Robust scatter statistic resistant to extreme outliers, used to measure light-curve and difference-image stability. |
| **MAST** | Barbara A. Mikulski Archive for Space Telescopes | STScI public archive serving Nancy Grace Roman Space Telescope products over cloud-native `s3://stpubdata`. |
| **MEP** | Multiepoch Photometry | AllWISE single-exposure photometry table (`allwise_p3as_mep`) providing 2010–2011 `W1` and `W2` measurements. |
| **MJD** | Modified Julian Date | Continuous astronomical day count ($\mathrm{JD} - 2400000.5$) used to timestamp Rubin, ZTF, and WISE observations. |
| **MRT** | Machine-Readable Table | Standardized fixed-width ASCII table format required by AAS journals and CDS VizieR (`paper/tab3_vetted_fader_candidates.mrt`). |
| **MW** | Milky Way | Our home spiral galaxy, whose Southern Disk and Bulge are monitored in Paper 1's Rubin Year-1 alert search. |
| **NASA** | National Aeronautics and Space Administration | U.S. space agency operating NEOWISE, Roman, and MAST archival services. |
| **NEO1–NEO11** | NEOWISE Reactivation Data Releases 1–11 | Annual cumulative `unWISE` co-add stacks hosted at NERSC spanning 2014 (`NEO1`) through the end of the NEOWISE mission in July 2024 (`NEO11`). |
| **NEOWISE** | Near-Earth Object Wide-field Infrared Survey Explorer | NASA all-sky mid-infrared time-domain survey (3.4 and 4.6 micron) used to detect dust-enshrouded faders. |
| **NEOWISE-R** | Near-Earth Object WISE Reactivation | Ten-year (2014–2024) all-sky $3.4\,\mu\mathrm{m}$ (`W1`) and $4.6\,\mu\mathrm{m}$ (`W2`) space survey providing bolometric survival baselines. |
| **NERSC** | National Energy Research Scientific Computing Center | U.S. Department of Energy supercomputing center hosting the public `unWISE` cumulative co-add FITS archive. |
| **NIR** | Near-Infrared | Wavelength regime ($0.8$--$2.5\,\mu\mathrm{m}$) where Roman WFI `F184`/`F213` resolves ultra-crowded Magellanic bars at $0.11''/\mathrm{pix}$. |
| **NOIRLab** | NSF National Optical-Infrared Astronomy Research Laboratory | U.S. ground-based optical-infrared astronomy center operating Astro Data Lab and the NOIRLab Source Catalog (NSC). |
| **NSC** | NOIRLab Source Catalog | Multi-epoch optical photometry catalog built from archival DECam and Mosaic exposures (`nsc_dr2.meas`). |
| **O94** | O'Donnell (1994) Extinction Law | Optical refinement of the CCM89 dust extinction curve implemented via `dust_extinction.parameter_averages.O94`. |
| **PM** | Proper Motion | Apparent angular motion of a star across the plane of the sky (mas/yr). |
| **PO** | Post-Explosion / Optical Prior Shorthand | Tabular or LaTeX shorthand used in survey comparison tables. |
| **PSF** | Point-Spread Function | Two-dimensional spatial brightness profile of an unresolved point source imaged through a telescope and atmosphere. |
| **Q3C** | Quad Tree Cube | Spatial sky-indexing extension in PostgreSQL/ADQL enabling fast cone searches on billion-row astronomy catalogs. |
| **QSO** | Quasi-Stellar Object (Quasar) | Luminous active galactic nucleus that appears point-like and must be filtered out of extragalactic stellar fader samples. |
| **RA / Dec** | Right Ascension / Declination | Celestial longitude and latitude coordinates on the sky (in degrees in ICRS). |
| **RCB** | R Coronae Borealis Star | Rare carbon-rich supergiant that undergoes sudden, multi-magnitude dust-condensation fadings mimicking a disappearing massive star. |
| **RMS** | Root Mean Square | Standard quadratic average residual used to report photometric calibration accuracy and Fourier light-curve fit scatter. |
| **RR** | RR Lyrae Variable / Risk Ratio | Pulsating horizontal-branch variable star or statistical risk-ratio shorthand. |
| **RRab** | RR Lyrae Type ab Pulsator | Fundamental-mode pulsating horizontal-branch star ($P \approx 0.4$--$0.8\,\mathrm{d}$) with asymmetric light curves; stroboscopically sampled minimum-light visits formed Paper 1's main false-positive channel. |
| **RSG** | Red Supergiant | Evolved, cool, luminous massive star ($M_{\mathrm{ZAMS}} \approx 8$--$30\,M_\odot$), the primary progenitor population for Type IIP and failed core-collapse supernovae. |
| **RUWE** | Renormalised Unit Weight Error | Gaia astrometric goodness-of-fit statistic; values below $1.4$ select well-behaved single-star solutions. |
| **SG** | Supergiant | Evolved massive star (red or yellow supergiant) representing candidate failed-supernova progenitors. |
| **SGR** | Soft Gamma Repeater / Sagittarius Field | Compact-remnant transient class or Galactic field shorthand. |
| **SGR I** | Sagittarius I Window | Low-extinction Galactic Bulge sightline covered by Gaia DR4 crowded-field (`SIF`) catalogs. |
| **SIF** | Service Interface Function | Gaia DR4 2D Sky Mapper crowded-field imaging mode (`gaiadr4.crowded_field_source`) that resolves dense stellar bars in the LMC, SMC, and Galactic Bulge. |
| **SMC** | Small Magellanic Cloud | Second-largest Milky Way satellite galaxy ($D = 62.8\,\mathrm{kpc}$), monitored via our 1,521-star Gaia DR4 watchlist and 14-year `unWISE` sweep. |
| **SN** | Supernova | Explosive death of a massive star or accreting white dwarf. |
| **SNR** | Signal-to-Noise Ratio | Ratio of measured flux or flux difference to its photometric uncertainty, expressed in units of $\sigma$. |
| **SQL** | Structured Query Language | Database query language used in Pitt-Google BigQuery to filter 17.56 million Rubin alerts server-side before download. |
| **TAP** | Table Access Protocol | Virtual Observatory web standard for executing remote ADQL queries against ESA Gaia, ARI, IRSA, and NOIRLab archives. |
| **TiO** | Titanium Oxide | Strong optical molecular absorption band ($705\,\mathrm{nm}$) diagnostic of cool, oxygen-rich M-type supergiants and AGB stars in Gaia XP spectra. |
| **UCA** | Unsupervised Classification of Apsis | Gaia DR4 87-channel standardized BP/RP spectrum table (`uca_neuron_xp_spectra`) used for molecular band vetting. |
| **unWISE** | Unblurred Coadds of WISE Imaging | Full-resolution stacked WISE and NEOWISE co-add image series (Lang 2014; Meisner et al. 2017, 2023) used for our 14-year Local Group difference-photometry census. |
| **UV** | Ultraviolet | Short-wavelength electromagnetic band (<400 nm) sensitive to hot progenitors and shock breakout. |
| **VISTA** | Visible and Infrared Survey Telescope for Astronomy | ESO 4.1\,m wide-field near-infrared survey telescope at Paranal Observatory. |
| **VMC** | VISTA Survey of the Magellanic Clouds | Deep multi-epoch $Y, J, K_s$ survey of the LMC and SMC providing archival near-infrared baselines. |
| **VV** | Vandenberg / Variability Value | Catalog variability or cross-match identifier. |
| **W1 / W2** | WISE Bands 1 and 2 | Mid-infrared filters centered at $3.4\,\mu\mathrm{m}$ (`W1`) and $4.6\,\mu\mathrm{m}$ (`W2`), sensitive to both stellar photospheres and warm circumstellar dust shells. |
| **WCS** | World Coordinate System | FITS header mapping between image pixel coordinates and celestial sky coordinates (`astropy.wcs.WCS`). |
| **WFI** | Wide Field Instrument | Primary 18-detector ($0.28\,\mathrm{deg}^2$, $0.11''/\mathrm{pix}$) optical/near-infrared camera on the Nancy Grace Roman Space Telescope. |
| **WISE** | Wide-field Infrared Survey Explorer | NASA mid-infrared space telescope that mapped the entire sky in 2010 before its 2014–2024 NEOWISE-R reactivation. |
| **XP** | BP/RP Low-Resolution Spectra | Continuously sampled Gaia Blue and Red Photometer spectrophotometry ($330$--$1050\,\mathrm{nm}$) used for molecular-band and synthetic-photometry checks. |
| **ZAMS** | Zero-Age Main Sequence | Initial hydrogen-burning stellar mass ($M_{\mathrm{ZAMS}}$) at birth, used to define the Red Supergiant Problem mass cutoff ($\sim 17\,M_\odot$). |
| **ZTF** | Zwicky Transient Facility | Wide-field optical time-domain survey at Palomar Observatory ($g, r, i$ bands, 2018–2025) used to vet Southern Rubin outliers and M31/M33 fade candidates. |
