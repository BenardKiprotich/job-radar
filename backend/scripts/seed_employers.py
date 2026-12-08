"""Seeds example employers. Idempotent: employers whose slug already exists are skipped.

Run with: uv run python scripts/seed_employers.py [--refresh] [--include-international]

By default only the Kenyan employers are seeded (Kenya first). International examples are
only created with --include-international, so employers you deleted are not resurrected.

--refresh also overwrites ats_type / ats_identifier / selector_config / careers_url of
existing employers that appear below (use after the source definitions here changed).
Names, country and the active flag are left alone.

EVERY ROW BELOW IS AN EXAMPLE. Review and correct slugs/identifiers before relying on them.
- Greenhouse / Lever / Ashby identifiers were checked against the public APIs on 2026-10-12
  (HTTP 200 with postings). Boards change; re-check if a run reports HTTP 404.
- The Workable identifier exists but was empty when checked.
- The Kenyan rows were checked against the live career sites on 2026-10-12 (selectors taken
  from the real markup). Rows named "blocked"/"unknown"/"no adapter" are inactive placeholders.
- Existing employers are skipped, except unconfigured placeholders (no identifier and no
  selectors, which could never be scraped anyway), which are upgraded to the definition below.
"""

import sys
from typing import Any

from job_radar.config.database import get_sessionmaker
from job_radar.modules.employers import repository, service
from job_radar.modules.employers.models import AtsType
from job_radar.modules.employers.schemas import EmployerCreate, EmployerUpdate
from job_radar.shared.exceptions import ConflictError

EXAMPLES: list[dict[str, Any]] = [
    # --- Greenhouse (EXAMPLE) ---
    {"name": "Stripe", "slug": "stripe", "careers_url": "https://stripe.com/jobs",
     "ats_type": AtsType.greenhouse, "ats_identifier": "stripe", "country": "United States"},
    {"name": "Airbnb", "slug": "airbnb", "careers_url": "https://careers.airbnb.com",
     "ats_type": AtsType.greenhouse, "ats_identifier": "airbnb", "country": "United States"},
    {"name": "Cloudflare", "slug": "cloudflare", "careers_url": "https://www.cloudflare.com/careers/",
     "ats_type": AtsType.greenhouse, "ats_identifier": "cloudflare", "country": "United States"},
    {"name": "GitLab", "slug": "gitlab", "careers_url": "https://about.gitlab.com/jobs/",
     "ats_type": AtsType.greenhouse, "ats_identifier": "gitlab", "country": "Remote"},
    {"name": "Datadog", "slug": "datadog", "careers_url": "https://careers.datadoghq.com",
     "ats_type": AtsType.greenhouse, "ats_identifier": "datadog", "country": "United States"},
    # --- Lever (EXAMPLE) ---
    {"name": "Spotify", "slug": "spotify", "careers_url": "https://www.lifeatspotify.com/jobs",
     "ats_type": AtsType.lever, "ats_identifier": "spotify", "country": "Sweden"},
    {"name": "Palantir", "slug": "palantir", "careers_url": "https://www.palantir.com/careers/",
     "ats_type": AtsType.lever, "ats_identifier": "palantir", "country": "United States"},
    {"name": "Lever Demo (sandbox board)", "slug": "leverdemo", "careers_url": "https://jobs.lever.co/leverdemo",
     "ats_type": AtsType.lever, "ats_identifier": "leverdemo", "country": "United States"},
    # --- Ashby (EXAMPLE) ---
    {"name": "Ashby", "slug": "ashby", "careers_url": "https://jobs.ashbyhq.com/ashby",
     "ats_type": AtsType.ashby, "ats_identifier": "ashby", "country": "United States"},
    {"name": "Ramp", "slug": "ramp", "careers_url": "https://jobs.ashbyhq.com/ramp",
     "ats_type": AtsType.ashby, "ats_identifier": "ramp", "country": "United States"},
    {"name": "Notion", "slug": "notion", "careers_url": "https://jobs.ashbyhq.com/notion",
     "ats_type": AtsType.ashby, "ats_identifier": "notion", "country": "United States"},
    {"name": "Linear", "slug": "linear", "careers_url": "https://jobs.ashbyhq.com/linear",
     "ats_type": AtsType.ashby, "ats_identifier": "linear", "country": "Remote"},
    # --- Workable (EXAMPLE, board was empty when checked) ---
    {"name": "Huspy", "slug": "huspy", "careers_url": "https://apply.workable.com/huspy/",
     "ats_type": AtsType.workable, "ats_identifier": "huspy", "country": "United Arab Emirates"},
    # --- KENYA FIRST: verified against the live career sites on 2026-10-12 ---
    {"name": "KCB Group", "slug": "kcb-group", "careers_url": "https://kcbgroup.com/careers",
     "ats_type": AtsType.oracle_cloud, "ats_identifier": "eoin.fa.em3.oraclecloud.com/CX_3001",
     "country": "Kenya"},
    {"name": "NCBA Group", "slug": "ncba", "careers_url": "https://ncbagroup.com/careers/join-our-team/",
     "ats_type": AtsType.generic_html, "country": "Kenya",
     "selector_config": {"item_selector": ".e-loop-item", "title_selector": "h3", "url_selector": "a",
                         "location_selector": "div.elementor-widget-container:not(:has(*))",
                         "posted_selector": ".elementor-post-info__item"}},
    {"name": "Jubilee Insurance", "slug": "jubilee-insurance",
     "careers_url": "https://jubileeinsurance.com/ke/career-opportunities/",
     "ats_type": AtsType.generic_html, "country": "Kenya",
     "selector_config": {"item_selector": ".card", "title_selector": "h2", "url_selector": "a.read-more",
                         "expiry_selector": ".date"}},
    {"name": "HF Group (HFC)", "slug": "hfcb", "careers_url": "https://hfcb.co.ke/careers",
     "ats_type": AtsType.generic_html, "country": "Kenya",
     "selector_config": {"item_selector": "div.rounded-xl.shadow-sm", "title_selector": "h3",
                         "url_selector": "a[href^=\"/careers/\"]", "department_selector": "span.text-brand-teal"}},
    {"name": "CIC Insurance Group", "slug": "cic-insurance", "careers_url": "https://careers.cicinsurancegroup.com/",
     "ats_type": AtsType.wordpress, "ats_identifier": "https://careers.cicinsurancegroup.com/?feed=job_feed",
     "selector_config": {"job_manager_ajax": True}, "country": "Kenya"},
    {"name": "Co-operative Bank of Kenya", "slug": "co-op-bank", "careers_url": "https://www.co-opbank.co.ke/careers/",
     "ats_type": AtsType.wordpress, "ats_identifier": "https://www.co-opbank.co.ke/career_tax/co-op-bank/feed/",
     "selector_config": {"visible_listing_url": "https://www.co-opbank.co.ke/career_tax/co-op-bank/",
                         "vacancy_path_prefix": "/careers/co-op-bank/",
                         "description_selector": "div.prose",
                         "default_location": "Nairobi, Kenya"},
     "country": "Kenya"},
    {"name": "Geminia Insurance", "slug": "geminia", "careers_url": "https://geminia.co.ke/careers/",
     "ats_type": AtsType.wordpress, "ats_identifier": "https://geminia.co.ke/?feed=job_feed",
     "selector_config": {"job_manager_ajax": True}, "country": "Kenya", "is_active": True},
    # National Bank lists its vacancies as PDF adverts on one page; the link text is the title.
    {"name": "National Bank of Kenya", "slug": "national-bank",
     "careers_url": "https://nationalbank.co.ke/about-us/careers",
     "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": True,
     "selector_config": {"item_selector": "a[href*=\"/dowloads/jobs/\"]", "title_selector": ".",
                         "pdf_detail": True}},
    # Absa's careers site is group-wide (mostly South Africa); the country returned by Workday
    # is appended to each location, so Kenyan postings are flagged and the rest are secondary.
    {"name": "Absa Bank Kenya", "slug": "absa-bank", "careers_url": "https://www.absa.africa/careers/",
     "ats_type": AtsType.workday, "ats_identifier": "absa.wd3.myworkdayjobs.com/absa/ABSAcareersite",
     "country": "Kenya", "is_active": True, "selector_config": {"search_text": "Kenya"}},
    # Britam's careers run on Oracle Taleo (careers section "ke"); verified 2026-10-12.
    # Equity's own site is behind bot protection, but its vacancies are on Oracle Taleo
    # (careers section "ext_new"); host and section read from the saved search page and
    # verified live 2026-10-12 (11 jobs). Group-wide board: non-Kenyan postings stay secondary.
    {"name": "Equity Bank", "slug": "equity-bank",
     "careers_url": "https://equitybank.taleo.net/careersection/ext_new/jobsearch.ftl",
     "ats_type": AtsType.taleo, "ats_identifier": "equitybank.taleo.net/ext_new",
     "country": "Kenya", "is_active": True},
    {"name": "Britam", "slug": "britam", "careers_url": "https://britam.com/careers/",
     "ats_type": AtsType.taleo, "ats_identifier": "britam.taleo.net/ke",
     "country": "Kenya", "is_active": True},
    # Standard Bank Group (Stanbic Kenya). The group careers site reads SmartRecruiters; the
    # `country=ke` filter makes this Kenya-only at the source (the group lists 100+ jobs
    # across Africa). Job links point at the group's own job-detail page.
    {"name": "Stanbic Bank Kenya (Standard Bank Group)", "slug": "stanbic-bank",
     "careers_url": "https://www.standardbank.com/sbg/standard-bank-group/careers/apply/jobs/view-all-jobs",
     "ats_type": AtsType.smartrecruiters, "ats_identifier": "StandardBankGroup",
     "selector_config": {
         "country": "ke",
         "job_url_template": "https://www.standardbank.com/sbg/standard-bank-group/careers/apply/jobs/view-all-jobs/job-detail?jobID={id}",
     },
     "country": "Kenya", "is_active": True},
    # --- Added 2026-10-12: each board below was verified live (HTTP 200 with a job list) ---
    {"name": "M-KOPA", "slug": "m-kopa", "careers_url": "https://jobs.ashbyhq.com/m-kopa",
     # Multi-country operator: no country, so only explicit Kenyan locations count as Kenya.
     "ats_type": AtsType.ashby, "ats_identifier": "m-kopa", "is_active": True, "always": True},
    # Group-wide Workday site; searchText pre-filters to postings that mention Kenya.
    {"name": "Old Mutual Kenya", "slug": "old-mutual",
     "careers_url": "https://oldmutual.wd3.myworkdayjobs.com/en-US/Old_Mutual_Careers",
     "ats_type": AtsType.workday, "ats_identifier": "oldmutual.wd3.myworkdayjobs.com/oldmutual/Old_Mutual_Careers",
     "selector_config": {"search_text": "Kenya"}, "country": "Kenya", "is_active": True},
    {"name": "One Acre Fund", "slug": "one-acre-fund", "careers_url": "https://oneacrefund.org/careers",
     "ats_type": AtsType.greenhouse, "ats_identifier": "oneacrefund", "is_active": True, "always": True},
    {"name": "Jumia", "slug": "jumia", "careers_url": "https://group.jumia.com/careers",
     "ats_type": AtsType.greenhouse, "ats_identifier": "jumia", "is_active": True, "always": True},
    {"name": "Copia", "slug": "copia", "careers_url": "https://jobs.smartrecruiters.com/copiakenya",
     "ats_type": AtsType.smartrecruiters, "ats_identifier": "copiakenya", "country": "Kenya", "is_active": True},
    {"name": "Optasia", "slug": "optasia", "careers_url": "https://apply.workable.com/optasia/",
     "ats_type": AtsType.workable, "ats_identifier": "optasia", "is_active": True, "always": True},
    {"name": "Apollo Agriculture", "slug": "apollo-agriculture",
     "careers_url": "https://jobs.lever.co/apolloagriculture",
     "ats_type": AtsType.lever, "ats_identifier": "apolloagriculture", "country": "Kenya", "is_active": True},
    # Oracle Cloud site CX_2; it had no openings when checked, so it fills in when they post.
    {"name": "Central Bank of Kenya", "slug": "central-bank-of-kenya",
     "careers_url": "https://www.centralbank.go.ke/cbkcareers/",
     "ats_type": AtsType.oracle_cloud, "ats_identifier": "esal.fa.ocs.oraclecloud.com/CX_2",
     "country": "Kenya", "is_active": True},
    # BambooHR boards. Africa's Talking had no openings when checked.
    {"name": "Cellulant", "slug": "cellulant", "careers_url": "https://cellulant.bamboohr.com/careers",
     "ats_type": AtsType.bamboohr, "ats_identifier": "cellulant", "country": "Kenya", "is_active": True},
    {"name": "Africa's Talking", "slug": "africas-talking", "careers_url": "https://africastalking.com/careers",
     "ats_type": AtsType.bamboohr, "ats_identifier": "africastalking", "country": "Kenya", "is_active": True},
    # --- Kenya, NOT ingestible yet (inactive placeholders; reason in the name) ---
    {"name": "Safaricom", "slug": "safaricom", "careers_url": "https://www.safaricom.co.ke/careers",
     "ats_type": AtsType.oracle_cloud, "ats_identifier": "egjd.fa.us6.oraclecloud.com/CX",
     "country": "Kenya", "is_active": True},
    # Checked 2026-10-12: no vacancy list in the static HTML (none published, or loaded by script).
    # Save the careers page from your browser if it shows openings and it can be wired up.
    # Family Bank lists each vacancy as a card with a linked PDF advert (verified 2026-10-30).
    {"name": "Family Bank", "slug": "family-bank",
     "careers_url": "https://familybank.co.ke/?page_id=2696",
     "ats_type": AtsType.generic_html,
     "selector_config": {"item_selector": ".block-link", "title_selector": "h5 a",
                         "url_selector": "h5 a", "expiry_selector": ".block-link-header p",
                         "pdf_detail": True},
     "country": "Kenya", "is_active": True},
    # SBM lists vacancy cards with labelled facts; position in the card says which is which
    # (verified 2026-10-30).
    {"name": "SBM Bank Kenya", "slug": "sbm-bank", "careers_url": "https://www.sbmbank.co.ke/jobs",
     "ats_type": AtsType.generic_html,
     "selector_config": {
         "item_selector": ".vacancies-list_content-item-hold",
         "title_selector": ".vacancies-list_item-top-col.w-full h3",
         "url_selector": ".vacancies-list_item-bottom a",
         "location_selector": ".vacancies-list_item-top-col:nth-child(3) .vacancies-list_item-top-col-item:nth-child(1) h3",
         "expiry_selector": ".vacancies-list_item-top-col:nth-child(3) .vacancies-list_item-top-col-item:nth-child(2)",
         "department_selector": ".vacancies-list_item-top-col:nth-child(2) .vacancies-list_item-top-col-item:nth-child(1) h3",
         "employment_type_selector": ".vacancies-list_item-top-col:nth-child(2) .vacancies-list_item-top-col-item:nth-child(2) h3",
         "detail_selector": ".jd-wrap_description"},
     "country": "Kenya", "is_active": True},
    # SAP SuccessFactors career site: read from its public sitemap (verified 2026-10-13).
    {"name": "Standard Chartered Kenya", "slug": "standard-chartered-kenya",
     "careers_url": "https://jobs.standardchartered.com/",
     "ats_type": AtsType.successfactors, "ats_identifier": "jobs.standardchartered.com",
     "country": "Kenya", "is_active": True},
    # I&M's site answers automated clients with HTTP 403 (bot protection); not evaded.
    {"name": "I&M Bank Kenya (blocked by bot protection)", "slug": "im-bank",
     "careers_url": "https://www.imbankgroup.com/ke/careers/",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    # IRA (checked 2026-11-09): www.ira.go.ke answers the scraper's honest user-agent with a reCAPTCHA
    # "Bot Verification" page (and robots.txt with 403), while another client string is served the
    # real page. Choosing a different user-agent to get past that would be evading bot protection,
    # so it is not fetched. careers_url is the site root: the vacancies page was not read.
    {"name": "Insurance Regulatory Authority (IRA) (blocks automated clients)", "slug": "ira",
     "careers_url": "https://www.ira.go.ke/",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    # --- Worth tracking, own careers pages (no ATS API found). Inactive until selectors are set;
    # --- save the page from your browser and it can be wired up. URLs are the careers links
    # --- found on each company's site on 2026-10-12.
    {"name": "Interswitch (selectors needed)", "slug": "interswitch",
     "careers_url": "https://interswitchgroup.com/company/careers",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    # Craft Silicon: the careers page draws its list by script, but the site publishes every
    # opening through the WordPress REST API (custom post type `job_opportunity`; robots.txt allows
    # all). It lists Bangalore and Ahmedabad roles too, so only Nairobi is kept (verified 2026-11-06:
    # 15 posts, 7 Nairobi, each opening present once per language).
    {"name": "Craft Silicon", "slug": "craft-silicon",
     "careers_url": "https://www.craftsilicon.com/career-culture/#opportunities-sections",
     "ats_type": AtsType.wp_rest,
     "ats_identifier": "https://www.craftsilicon.com/wp-json/wp/v2/job_opportunity",
     "selector_config": {"keep_locations": ["Nairobi", "Kenya"]},
     "country": "Kenya", "is_active": True},
    {"name": "Pesapal (careers page not found)", "slug": "pesapal", "careers_url": "https://www.pesapal.com",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    {"name": "Kenya Revenue Authority (selectors needed)", "slug": "kra",
     "careers_url": "https://www.kra.go.ke/careers",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    {"name": "Kenya Power (blocks automated clients)", "slug": "kenya-power",
     "careers_url": "https://www.kplc.co.ke/careers",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    {"name": "KenGen (selectors needed)", "slug": "kengen", "careers_url": "https://careers.kengen.co.ke/",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    {"name": "Telkom Kenya (selectors needed)", "slug": "telkom-kenya",
     "careers_url": "https://telkom.co.ke/about-us/careers/",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    {"name": "Sanlam Kenya (selectors needed)", "slug": "sanlam-kenya",
     "careers_url": "https://ke.sanlamallianz.com/life-insurance/about/careers",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    # APA Insurance hires through the Apollo Group's hSenid Biz / PeoplesHR portal, whose list is a
    # public JSON call (verified 2026-11-10: 6 vacancies, each with a PDF advert).
    {"name": "APA Insurance", "slug": "apa-insurance",
     "careers_url": "https://apollogrouprec.peopleshr.com/",
     "ats_type": AtsType.peopleshr, "ats_identifier": "apollogrouprec.peopleshr.com",
     "country": "Kenya", "is_active": True},
    # Madison keeps old adverts on its page: the deadline in each advert decides what is listed
    # (verified 2026-10-30: all four on the page had already closed).
    {"name": "Madison Insurance", "slug": "madison-insurance",
     "careers_url": "https://www.madison.co.ke/careers/",
     "ats_type": AtsType.generic_html,
     "selector_config": {"item_selector": ".careers-col", "title_selector": ".careers-position",
                         "url_selector": "a.read-more-btn",
                         "location_selector": ".careers-location span:nth-child(2)",
                         "department_selector": ".careers-dept", "detail_selector": "#container"},
     "country": "Kenya", "is_active": True},
    {"name": "Liberty Kenya (selectors needed)", "slug": "liberty-kenya",
     "careers_url": "https://www.libertykenya.co.ke/careers",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    {"name": "PwC Kenya (blocks automated clients)", "slug": "pwc-kenya", "careers_url": "https://www.pwc.com/ke",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    # Server-rendered list at dtbk.dtbafrica.com; each job's own page holds the full advert.
    {"name": "DTB Kenya", "slug": "dtb", "careers_url": "https://dtbk.dtbafrica.com/careers",
     "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": True,
     "selector_config": {"item_selector": ".job-post-card", "title_selector": "h5.job-title",
                         "url_selector": "a.view-jobs", "department_selector": "h5.job-category",
                         "location_selector": ".location-badge:nth-of-type(1)",
                         "expiry_selector": ".location-badge:nth-of-type(2)",
                         "detail_selector": ".job-description"}},
    # TODO: verify careers_url and fill selector_config.
    {"name": "Kenya Airways (PLACEHOLDER)", "slug": "kenya-airways", "careers_url": "https://www.kenya-airways.com",
     "ats_type": AtsType.generic_html, "selector_config": {}, "country": "Kenya", "is_active": False},
    # --- Added 2026-10-13: payments, banks, insurers, consultancies, public bodies, international ---
    # Working boards. Global employers are filtered to Kenya at the source (Workday search_text).
    {"name": "Visa", "slug": "visa", "careers_url": "https://corporate.visa.com/en/jobs/", "ats_type": AtsType.workday, "ats_identifier": "visa.wd5.myworkdayjobs.com/visa/Visa", "selector_config": {"search_text": "Kenya"}, "country": "Kenya", "is_active": True},
    {"name": "Mastercard", "slug": "mastercard", "careers_url": "https://careers.mastercard.com/", "ats_type": AtsType.workday, "ats_identifier": "mastercard.wd1.myworkdayjobs.com/mastercard/CorporateCareers", "selector_config": {"search_text": "Kenya"}, "country": "Kenya", "is_active": True},
    {"name": "Citi", "slug": "citi", "careers_url": "https://jobs.citi.com/", "ats_type": AtsType.workday, "ats_identifier": "citi.wd5.myworkdayjobs.com/citi/2", "selector_config": {"search_text": "Nairobi"}, "country": "Kenya", "is_active": True},
    {"name": "Accenture", "slug": "accenture", "careers_url": "https://www.accenture.com/ke-en/careers", "ats_type": AtsType.workday, "ats_identifier": "accenture.wd103.myworkdayjobs.com/accenture/AccentureCareers", "selector_config": {"search_text": "Kenya"}, "country": "Kenya", "is_active": True},
    {"name": "Deloitte", "slug": "deloitte", "careers_url": "https://www2.deloitte.com/ke/en/careers.html", "ats_type": AtsType.smartrecruiters, "ats_identifier": "Deloitte6", "selector_config": {"country": "ke"}, "country": "Kenya", "is_active": True},
    {"name": "Ecobank", "slug": "ecobank", "careers_url": "https://ecobank.com/group/careers", "ats_type": AtsType.oracle_cloud, "ats_identifier": "fa-emqf-saasfaprod1.fa.ocs.oraclecloud.com/CX_1004", "country": None, "is_active": True},
    {"name": "KPMG Kenya", "slug": "kpmg-kenya", "careers_url": "https://kpmg.com/ke/en/careers/experienced-hires.html", "ats_type": AtsType.generic_html, "selector_config": {"item_selector": "a[href*=\"/careers/experienced-hires/20\"]", "title_selector": "."}, "country": "Kenya", "is_active": True},
    {"name": "UNHCR", "slug": "unhcr", "careers_url": "https://www.unhcr.org/careers-unhcr", "ats_type": AtsType.workday, "ats_identifier": "unhcr.wd3.myworkdayjobs.com/unhcr/External", "selector_config": {"search_text": "Kenya"}, "country": "Kenya", "is_active": True},
    # Inactive placeholders: careers page found, but nothing we can read yet (reason in the name).
    {"name": "IPSL (Pesalink) (jobs load from its CMS: no adapter)", "slug": "ipsl-pesalink", "careers_url": "https://pesalink.co.ke/for-me/careers", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "DPO Group (jobs are listed on LinkedIn only)", "slug": "dpo-group", "careers_url": "https://dpogroup.com/careers", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "Network International (blocks automated clients)", "slug": "network-international", "careers_url": "https://www.network.global/careers/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "Liquid Intelligent Technologies (no vacancy list found)", "slug": "liquid-intelligent-technologies", "careers_url": "https://liquid.tech/careers/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    # Airtel Africa recruits on Oracle Recruiting Cloud, all countries on one board (verified 2026-10-30).
    {"name": "Airtel Africa", "slug": "airtel-kenya", "careers_url": "https://erey.fa.em3.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/jobs", "ats_type": AtsType.oracle_cloud, "ats_identifier": "erey.fa.em3.oraclecloud.com/CX_1", "country": None, "is_active": True},
    {"name": "Access Bank (Workable widget without a company page)", "slug": "access-bank", "careers_url": "https://careers.accessbankplc.com/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "Prime Bank (robots.txt disallows its careers page)", "slug": "prime-bank", "careers_url": "https://www.primebank.co.ke/careers/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "Bank of Africa Kenya (watching: no current openings)", "slug": "bank-of-africa-kenya", "careers_url": "https://boakenya.com/job-listing/", "ats_type": AtsType.generic_html, "selector_config": {"empty_markers": ["No Current Openings"]}, "country": "Kenya", "is_active": True},
    {"name": "GTBank Kenya (no vacancy list found)", "slug": "gtbank-kenya", "careers_url": "https://www.gtbank.co.ke/about/careers", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "Kingdom Bank (blocks automated access)", "slug": "kingdom-bank", "careers_url": "https://www.kingdombankltd.co.ke/careers/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "Credit Bank (PDF adverts without titles)", "slug": "credit-bank", "careers_url": "https://creditbank.co.ke/careers/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    # Sidian: vacancies sit in a tab of the About page; the standing "Open Application" entry has no
    # department class, so it is not read as a job (verified 2026-10-30).
    {"name": "Sidian Bank", "slug": "sidian-bank", "careers_url": "https://sidianbank.co.ke/about-sidian-bank/", "ats_type": AtsType.generic_html, "selector_config": {"item_selector": ".career-item[class*=\"vacancy_dept-\"]", "title_selector": "h2", "url_selector": "a.fusion-button", "expiry_selector": ".career-meta p:last-child", "detail_selector": "article.vacancy .post-content"}, "country": "Kenya", "is_active": True},
    {"name": "UBA Kenya (no careers page found)", "slug": "uba-kenya", "careers_url": "https://www.ubagroup.com/countries/ke/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "Gulf African Bank", "slug": "gulf-african-bank", "careers_url": "https://gulfafricanbank.com/about-us/career-opportunities/", "ats_type": AtsType.generic_html, "selector_config": {"item_selector": ".news-tile", "title_selector": "h3", "expiry_selector": "p"}, "country": "Kenya", "is_active": True},
    {"name": "ICEA LION (careers page not found)", "slug": "icea-lion", "careers_url": "https://www.icealion.com", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "Minet Kenya (applications by e-mail only: no list)", "slug": "minet-kenya", "careers_url": "https://www.minet.com/careers/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "AAR Insurance (careers page not found)", "slug": "aar-insurance", "careers_url": "https://aar-insurance.com", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "Nairobi Securities Exchange (no vacancy list found)", "slug": "nse", "careers_url": "https://www.nse.co.ke/careers/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "CDSC (careers page not found)", "slug": "cdsc", "careers_url": "https://www.cdsckenya.com", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "EY Kenya", "slug": "ey-kenya", "careers_url": "https://careers.ey.com/",
     "ats_type": AtsType.successfactors, "ats_identifier": "careers.ey.com",
     "country": "Kenya", "is_active": True},
    {"name": "NTT DATA (no Kenya board found)", "slug": "ntt-data", "careers_url": "https://careers.nttdata.com/global/en/home", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "Social Health Authority (lists appointed candidates only)", "slug": "social-health-authority", "careers_url": "https://www.sha.go.ke/vacancies/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "NSSF Kenya (watching: no job openings)", "slug": "nssf-kenya", "careers_url": "https://www.nssf.or.ke/careers", "ats_type": AtsType.generic_html, "selector_config": {"empty_markers": ["There are currently no job openings"]}, "country": "Kenya", "is_active": True},
    {"name": "Kenya Ports Authority (site certificate error)", "slug": "kenya-ports-authority", "careers_url": "https://www.kpa.co.ke/Vacancies", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "ICT Authority (no vacancy list yet)", "slug": "ict-authority", "careers_url": "https://www.icta.go.ke/current-vacancies", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "Kenya Pipeline Company (own e-recruitment portal: no adapter)", "slug": "kenya-pipeline", "careers_url": "https://www.kpc.co.ke/career/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "World Bank Group", "slug": "world-bank-group",
     "careers_url": "https://worldbankgroup.csod.com/ux/ats/careersite/1/home?c=worldbankgroup",
     "ats_type": AtsType.cornerstone, "ats_identifier": "worldbankgroup.csod.com/1",
     "selector_config": {"country_codes": ["KE"]}, "country": "Kenya", "is_active": True},
    # Postbank: the careers page shows no deadlines; the recruitment portal's own JSON has them.
    {"name": "Postbank Kenya", "slug": "postbank-kenya", "careers_url": "https://postbank.co.ke/careers/",
     "ats_type": AtsType.postbank, "ats_identifier": "recruitment.postbank.co.ke",
     "country": "Kenya", "is_active": True},
    # Victoria Commercial Bank hires through the SnapStar Talent portal (slug "vcb"); the vacancy
    # list is drawn by script, so the adapter reads the sitemap and each page's JobPosting data
    # (verified 2026-11-05: the page and the sitemap list the same two jobs).
    {"name": "Victoria Commercial Bank", "slug": "victoria-commercial-bank",
     "careers_url": "https://snapstartalent.com/vcb/vacancies",
     "ats_type": AtsType.snapstar, "ats_identifier": "vcb", "country": "Kenya", "is_active": True},
    # AAA Growers is deliberately NOT listed: its application form asks for an ID number, payslip
    # and gender, so it was removed on purpose. Listing it here brought it back on 2026-11-09.
    {"name": "UNDP (own job list: no adapter)", "slug": "undp", "careers_url": "https://jobs.undp.org/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "UNICEF (no adapter)", "slug": "unicef", "careers_url": "https://jobs.unicef.org/", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "WFP (no job board found)", "slug": "wfp", "careers_url": "https://www.wfp.org/careers", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    {"name": "African Development Bank (no job board found)", "slug": "afdb", "careers_url": "https://www.afdb.org/en/about-us/careers", "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False},
    # Public Service Commission of Kenya: a server-rendered table of advertised posts; rows have no
    # link (ASP.NET postbacks), so the advert number becomes the job's URL fragment.
    {"name": "Public Service Commission of Kenya (PSCK jobs)", "slug": "psck-jobs",
     "careers_url": "https://www.psckjobs.go.ke/ActiveJobsAdverts.aspx",
     "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": False,
     "selector_config": {"item_selector": "tr:not([style])", "title_selector": "td:nth-child(3)",
                         "department_selector": "td:nth-child(5)",
                         "employment_type_selector": "td:nth-child(8)",
                         "posted_selector": "td:nth-child(9)", "expiry_selector": "td:nth-child(10)",
                         "id_selector": "td:nth-child(2)",
                         "url_template": "https://www.psckjobs.go.ke/ActiveJobsAdverts.aspx#{id}"}},
    # Zeraki (education technology, Nairobi): its careers page is a Wix site whose job list is in the
    # server-rendered HTML and each job page holds its description in two sections; the component
    # ids below are stable per page element. Verified 2026-10-13.
    {"name": "Zeraki", "slug": "zeraki", "careers_url": "https://www.zeraki.app/jobs",
     "ats_type": AtsType.generic_html, "country": "Kenya", "is_active": True,
     "selector_config": {"item_selector": "div[id^=\"comp-lkumxncz2__\"]", "title_selector": "h2",
                         "location_selector": "[id^=\"comp-lkumxnd9__\"] p",
                         "detail_selector": "#comp-lkumxltx, #comp-lkumxlv3"}},
]  # fmt: skip


def _is_unconfigured_placeholder(employer: Any) -> bool:
    return not employer.ats_identifier and not employer.selector_config


def main() -> None:
    refresh = "--refresh" in sys.argv[1:]
    international = "--include-international" in sys.argv[1:]
    created = upgraded = skipped = 0
    with get_sessionmaker()() as db:
        for row in EXAMPLES:
            # `always`: an international company whose Kenyan postings we want (verified).
            if row.get("country") != "Kenya" and not row.get("always") and not international:
                skipped += 1
                continue
            row = {k: v for k, v in row.items() if k != "always"}
            try:
                service.create_employer(db, EmployerCreate(**row))
                created += 1
            except ConflictError:
                existing = repository.get_by_slug(db, row["slug"])
                if existing is not None and _is_unconfigured_placeholder(existing):
                    service.update_employer(db, existing.id, EmployerUpdate(**row))
                    upgraded += 1
                elif existing is not None and refresh:
                    source = {
                        k: row[k]
                        for k in ("ats_type", "ats_identifier", "selector_config", "careers_url")
                        if k in row
                    }
                    service.update_employer(db, existing.id, EmployerUpdate(**source))
                    upgraded += 1
                else:
                    skipped += 1
    print(
        f"seeded {created} employers, upgraded {upgraded} placeholders, skipped {skipped} existing"
    )


if __name__ == "__main__":
    main()
