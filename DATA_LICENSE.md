# Data licence and attribution

This file covers the **data** in the versioned reference database files
(`data/pgx_vN.sqlite3`), built by the `preload_database` command. It does not
cover the PGxStarFinder source code.

Each version file is built from the services below, and keeps their answers
for every star allele of the chosen genes. The file records which version it
is, which genes it holds, when it was built and which code commit built it
(the `data_version` table).

## Licence of the data files

Because the files contain data from PharmVar and ClinPGx, which are licensed
under the Creative Commons Attribution-ShareAlike 4.0 International licence
(CC BY-SA 4.0), the data files are shared under the same licence:
<https://creativecommons.org/licenses/by-sa/4.0/>.

You may share and adapt the data files, including for commercial use, as long
as you credit the sources below and share any adapted version under the same
licence.

## Sources

| Source | What the files hold from it | Licence | Attribution |
|---|---|---|---|
| PharmVar (Pharmacogene Variation Consortium) | Star allele names, PharmVar IDs, allele descriptions and defining variants | CC BY-SA 4.0 | Data from PharmVar, <https://www.pharmvar.org>. See the PharmVar terms and conditions. |
| ClinPGx (including PharmGKB) | Drug annotations and guideline details | CC BY-SA 4.0 | Data from ClinPGx, <https://www.clinpgx.org>. See the ClinPGx data usage policy. |
| CPIC (Clinical Pharmacogenetics Implementation Consortium) | Allele function and academic findings | CC0 1.0 (public domain) | CPIC asks for attribution: primary source <https://cpicpgx.org>, and the relevant CPIC guideline publications. |
| VariantValidator (VVrest2 via SHAIP; Universities of Leicester and Manchester) | Validated HGVS descriptions, transcripts and protein consequences | Outputs used through the API; VariantValidator's licence does not need to apply (confirmed by the VariantValidator team, 11 Dec 2026) | Variants validated with VariantValidator, <https://variantvalidator.org>. Please cite Freeman PJ et al., *Human Mutation* 2018;39:61–68, <https://doi.org/10.1002/humu.23348>, and Freeman PJ et al., *Nature Genetics* 2024;56:2284–2286, <https://doi.org/10.1038/s41588-024-01938-w>. |
| gnomAD (via VariantValidator) | Population allele frequencies | Released without restriction on use | Genome Aggregation Database (gnomAD), <https://gnomad.broadinstitute.org>. |
| HGNC | HGNC gene IDs | CC0 (public domain); attribution not required but recommended | HUGO Gene Nomenclature Committee (HGNC), <https://www.genenames.org>, HGNC (RRID:SCR_002827). Please cite Seal RL, Braschi B, Gray K, McClay J, Tweedie S, Bruford EA. "Genenames.org: the HGNC and PGNC resources in 2026", *Nucleic Acids Research* 2026;54(D1):D1098, <https://academic.oup.com/nar/article/54/D1/D1098/8341922> (PMID 41287213). |

## Disclaimer

The data are provided for information and education, not for clinical
decisions. As VariantValidator's own terms say, clinical decisions about
individual patients should be made with a healthcare professional with
expertise in the relevant genes. The sources may correct or change their
answers after a version was built, so always check the original sources for
the most current content.
