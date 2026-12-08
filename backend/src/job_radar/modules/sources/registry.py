"""Maps an employer's ats_type to the adapter that can fetch it."""

from job_radar.modules.employers.models import AtsType
from job_radar.modules.sources.ashby import AshbySource
from job_radar.modules.sources.bamboohr import BambooHrSource
from job_radar.modules.sources.base import JobSource
from job_radar.modules.sources.cornerstone import CornerstoneSource
from job_radar.modules.sources.generic_html import GenericHtmlSource
from job_radar.modules.sources.greenhouse import GreenhouseSource
from job_radar.modules.sources.http import HttpFetcher
from job_radar.modules.sources.lever import LeverSource
from job_radar.modules.sources.oracle_cloud import OracleCloudSource
from job_radar.modules.sources.peopleshr import PeoplesHrSource
from job_radar.modules.sources.postbank import PostbankSource
from job_radar.modules.sources.smartrecruiters import SmartRecruitersSource
from job_radar.modules.sources.snapstar import SnapStarSource
from job_radar.modules.sources.successfactors import SuccessFactorsSource
from job_radar.modules.sources.taleo import TaleoSource
from job_radar.modules.sources.wordpress import WordPressSource
from job_radar.modules.sources.workable import WorkableSource
from job_radar.modules.sources.workday import WorkdaySource
from job_radar.modules.sources.wp_rest import WpRestSource


def build_sources(
    fetcher: HttpFetcher, user_agent: str, max_undated_age_days: int = 0
) -> dict[AtsType, JobSource]:
    return {
        AtsType.greenhouse: GreenhouseSource(fetcher),
        AtsType.lever: LeverSource(fetcher),
        AtsType.ashby: AshbySource(fetcher),
        AtsType.workable: WorkableSource(fetcher),
        AtsType.smartrecruiters: SmartRecruitersSource(fetcher, max_undated_age_days),
        AtsType.generic_html: GenericHtmlSource(fetcher, user_agent),
        AtsType.oracle_cloud: OracleCloudSource(fetcher),
        AtsType.wordpress: WordPressSource(fetcher),
        AtsType.workday: WorkdaySource(fetcher),
        AtsType.taleo: TaleoSource(fetcher),
        AtsType.bamboohr: BambooHrSource(fetcher),
        AtsType.successfactors: SuccessFactorsSource(fetcher),
        AtsType.cornerstone: CornerstoneSource(fetcher),
        AtsType.postbank: PostbankSource(fetcher),
        AtsType.snapstar: SnapStarSource(fetcher),
        AtsType.wp_rest: WpRestSource(fetcher),
        AtsType.peopleshr: PeoplesHrSource(fetcher),
    }
