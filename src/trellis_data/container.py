"""Composition root for trellis_data: the only place adapters are chosen and wired."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path
from typing import Any

from trellis_core.config.runtime import RuntimeSettings
from trellis_core.domain.cases import Provenance
from trellis_core.domain.errors import TrellisError
from trellis_core.guard.llm_guard import (
    Budget,
    GuardedTransport,
    UsageLedger,
    provider_keys,
    verify_free,
)
from trellis_core.guard.llm_models import LLM, LLMRole, ModelsFile
from trellis_data.config.guidance import load_prompt, render_guidance
from trellis_data.config.yaml_domain_config import YamlDomainConfigLoader
from trellis_data.config.yaml_models_config import YamlModelsConfigLoader
from trellis_data.config.yaml_taxonomy import (
    FirestoreConfig,
    load_firestore_config,
    load_taxonomy,
)
from trellis_data.domain.errors import DomainConfigError, DraftError, StorageError
from trellis_data.domain.models import CONFIDENTIAL
from trellis_data.domain.tags import NewCase, Pool, StoredCase, Taxonomy, tag_new
from trellis_data.packs.build_packs import CASE_LICENCE, BuildPublicSample
from trellis_data.ports import (
    CaseGrader,
    CaseStore,
    ChatModel,
    PublicDatasetSource,
)
from trellis_data.quality.adapters.crosscheck_store import JsonlCrossCheckStore
from trellis_data.quality.adapters.csv_review import CsvReviewSheet
from trellis_data.quality.adapters.groq_chat import OpenAICompatChat
from trellis_data.quality.adapters.report_writer import FileReportWriter
from trellis_data.quality.cross_check import CrossCheck, Progress
from trellis_data.quality.export_review import ExportPackReview, ExportReview
from trellis_data.quality.import_review import ImportReview
from trellis_data.quality.verification import Severity, check_structure
from trellis_data.quality.verify_cases import VerifyCases
from trellis_data.sources.adapters.extractors.file_extractor import FileDocumentExtractor
from trellis_data.sources.adapters.hf.source import HfPublicSource
from trellis_data.sources.adapters.xlsx_catalogue import XlsxCatalogue
from trellis_data.sources.adapters.yaml_public_config import YamlPublicConfigLoader
from trellis_data.sources.build_registry import BuildRegistry
from trellis_data.sources.import_public import ImportPublic
from trellis_data.sources.ingest_documents import IngestDocuments
from trellis_data.sources.public import PublicDatasetSpec
from trellis_data.storage.backup import is_due, write_backup
from trellis_data.storage.cached_store import CachedCases
from trellis_data.storage.case_cache import CaseCache
from trellis_data.storage.firestore_setup import open_firestore
from trellis_data.storage.jsonl_store import (
    JsonlPublicCaseStore,
    JsonlSectionStore,
    read_jsonl,
)
from trellis_data.storage.shared_cases import Drafts, MemoryCases, SharedCases

PROMPT_VERSION = "v1"
CROSS_CHECK_SEED = 20261223
JudgingGraderFactory = Callable[[ChatModel], CaseGrader]


@dataclass(frozen=True)
class DataPaths:
    """Filesystem layout, all relative to one project root."""

    root: Path

    @property
    def config(self) -> Path:
        """config/domains."""
        return self.root / "config" / "domains"

    @property
    def interim(self) -> Path:
        """data/interim."""
        return self.root / "data" / "interim"

    @property
    def catalogue(self) -> Path:
        """data/catalogue.xlsx."""
        return self.root / "data" / "catalogue.xlsx"

    @property
    def prompts(self) -> Path:
        """prompts/."""
        return self.root / "prompts"

    @property
    def public_config(self) -> Path:
        """config/public_datasets.yaml."""
        return self.root / "config" / "public_datasets.yaml"

    @property
    def hf_cache(self) -> Path:
        """data/cache/hf (gitignored)."""
        return self.root / "data" / "cache" / "hf"

    @property
    def models_config(self) -> Path:
        """config/models.yaml."""
        return self.root / "config" / "models.yaml"

    @property
    def crosscheck(self) -> Path:
        """data/cache/crosscheck (gitignored: raw model answers)."""
        return self.root / "data" / "cache" / "crosscheck"

    @property
    def usage(self) -> Path:
        """data/cache/usage: request ledger and per-run audit log (gitignored)."""
        return self.root / "data" / "cache" / "usage"

    @property
    def review_sheet(self) -> Path:
        """data/review/review.csv."""
        return self.root / "data" / "review" / "review.csv"

    @property
    def public_cases(self) -> Path:
        """data/interim/public."""
        return self.interim / "public"


class DataContainer:
    """Builds use cases with concrete adapters."""

    def __init__(
        self,
        paths: DataPaths,
        documents_sheet: str = "India sources",
        grader_names: frozenset[str] | None = None,
        case_grader: CaseGrader | None = None,
        judging_grader: JudgingGraderFactory | None = None,
        notify: Callable[[str], None] = lambda _: None,
        shared: CachedCases | None = None,
    ) -> None:
        """notify: shows a message to the user. shared: replaces the Firestore store (tests)."""
        self.paths = paths
        self._documents_sheet = documents_sheet
        self._grader_names = grader_names  # injected by trellis_cli from trellis_evals
        self._case_grader = case_grader  # likewise; None skips the grader self-test
        self._judging_grader = judging_grader  # code graders + llm_judge on a given model
        self._notify = notify
        self._shared = shared

    @cached_property
    def configs(self) -> YamlDomainConfigLoader:
        """Domain config loader."""
        return YamlDomainConfigLoader(self.paths.config)

    @cached_property
    def sections(self) -> JsonlSectionStore:
        """Section store."""
        return JsonlSectionStore(self.paths.interim)

    def build_registry(self) -> BuildRegistry:
        """Registry use case."""
        return BuildRegistry(
            XlsxCatalogue(self.paths.catalogue, documents_sheet=self._documents_sheet)
        )

    def ingest(self) -> IngestDocuments:
        """Ingest use case."""
        return IngestDocuments(self.configs, FileDocumentExtractor(self.paths.root), self.sections)

    @cached_property
    def cases(self) -> SharedCases:
        """The shared cases: the source of truth for every command."""
        return SharedCases(self.shared_store())

    @cached_property
    def scoring_cases(self) -> SharedCases:
        """The shared cases that may be scored."""
        return SharedCases(self.shared_store(), scoring_only=True)

    def drafts(self, domain: str, topics: Sequence[str]) -> Drafts:
        """The drafts of the given subsectors. Named one by one, so none is included by chance."""
        unknown = sorted(set(topics) - set(self.configs.load(domain).weights.topics))
        if unknown:
            raise DomainConfigError(f"unknown topics in {domain}: {', '.join(unknown)}")
        return Drafts(self.shared_store(), topics)

    def verify(self, cases: CaseStore | None = None) -> VerifyCases:
        """verify use case, over the shared cases unless others are given."""
        return VerifyCases(
            self.configs,
            self.sections,
            cases or self.cases,
            FileReportWriter(self.paths.interim),
            self._case_grader,
        )

    def _public_source(
        self, spec: PublicDatasetSpec, provenance: Provenance
    ) -> PublicDatasetSource:
        return HfPublicSource(spec, provenance, self.paths.hf_cache)

    def import_public(self) -> ImportPublic:
        """import-public use case."""
        return ImportPublic(
            XlsxCatalogue(self.paths.catalogue, documents_sheet=self._documents_sheet),
            YamlPublicConfigLoader(self.paths.public_config),
            self._public_source,
            JsonlPublicCaseStore(self.paths.public_cases, self.paths.root),
        )

    def models(self) -> ModelsFile:
        """config/models.yaml."""
        return YamlModelsConfigLoader(self.paths.models_config).load()

    def budget(self, run: str) -> Budget:
        """Daily caps over the shared usage ledger."""
        return Budget(self.models(), UsageLedger(self.paths.usage / "requests.jsonl"), run)

    def _chat(self, llm: LLM, models: ModelsFile, transport: GuardedTransport) -> ChatModel:
        provider = models.providers[llm.provider]
        key = os.environ.get(provider.api_key_env, "").strip()
        if not key:
            raise DomainConfigError(
                f"set {provider.api_key_env} in the environment (e.g. uv run --env-file .env)"
            )
        return OpenAICompatChat(llm, provider.base_url, key, transport=transport)

    def cross_check_models(self) -> tuple[list[LLM], LLM]:
        """The three cross-check models and their judge."""
        models = self.models()
        return models.by_role(LLMRole.CROSS_CHECK), models.by_role(LLMRole.CROSS_CHECK_JUDGE)[0]

    def verify_free(self, chosen: Sequence[LLM]) -> dict[tuple[str, str], str]:
        """Confirm the chosen models are free (GET /models; OpenRouter pricing must be 0)."""
        try:
            return asyncio.run(verify_free(self.models(), chosen, os.environ))
        except TrellisError as exc:
            raise DomainConfigError(str(exc)) from exc

    def cross_check(
        self,
        progress: Progress,
        budget: Budget,
        verified: Mapping[tuple[str, str], str],
        seed: int = CROSS_CHECK_SEED,
        cases: CaseStore | None = None,
    ) -> CrossCheck:
        """cross-check use case (needs the judging grader injected by trellis_cli)."""
        if self._judging_grader is None:
            raise DomainConfigError("cross-check needs graders; run it through the trellis CLI")
        models = budget.models
        cross, judge = self.cross_check_models()
        transport = GuardedTransport(budget, verified, keys=provider_keys(models, os.environ))
        return CrossCheck(
            cases or self.scoring_cases,
            JsonlCrossCheckStore(self.paths.crosscheck),
            [self._chat(llm, models, transport) for llm in cross],
            judge.name,
            self._judging_grader(self._chat(judge, models, transport)),
            seed,
            progress,
        )

    def _source_terms(self, domain: str) -> dict[str, tuple[str, str]]:
        """doc_id -> (publisher, reuse terms) from the catalogue's document sources."""
        documents = self.build_registry().execute().registry.documents
        by_publisher: dict[str, str] = {}
        last = ""
        for doc in documents:
            terms = last if doc.reuse_terms.strip().lower() == "as above" else doc.reuse_terms
            last = terms
            by_publisher.setdefault(doc.publisher, terms)
        hosts = {
            "rbi.org.in": "Reserve Bank of India",
            "npci.org.in": "NPCI",
            "irdai.gov.in": "IRDAI",
            "policyholder.gov.in": "IRDAI",
        }
        out: dict[str, tuple[str, str]] = {}
        for spec in self.configs.load(domain).documents:
            publisher = next((p for h, p in hosts.items() if h in spec.source_url), "")
            out[spec.doc_id] = (
                spec.publisher or publisher or "the publisher",
                spec.licence
                or by_publisher.get(publisher, "check the publisher's terms before redistributing"),
            )
        return out

    def build_public_sample(self, domain: str, seed: int = CROSS_CHECK_SEED) -> BuildPublicSample:
        """Public-sample pack use case."""
        public = [c.id for c in self.shared_store().query(domain, Pool.PUBLIC.value)]
        return BuildPublicSample(
            self.configs, self.scoring_cases, self._source_terms(domain), seed, public
        )

    @property
    def packs(self) -> Path:
        """packs/."""
        return self.paths.root / "packs"

    def export_review(self, seed: int = CROSS_CHECK_SEED) -> ExportReview:
        """review.csv export."""
        return ExportReview(CsvReviewSheet(self.paths.review_sheet, self.paths.root), seed)

    def export_pack_review(self, sheet: Path) -> ExportPackReview:
        """Sheet with one pack's unreviewed cases."""
        return ExportPackReview(
            self.cases,
            JsonlCrossCheckStore(self.paths.crosscheck),
            CsvReviewSheet(sheet, self.paths.root),
            self.source_titles,
        )

    def source_titles(self, domain: str) -> dict[str, str]:
        """doc_id -> document title, so a reviewer can find the rule."""
        return {d.doc_id: d.title for d in self.configs.load(domain).documents}

    def import_review(self, sheet: Path | None = None) -> ImportReview:
        """Review sheet import (default: review.csv)."""
        return ImportReview(
            CsvReviewSheet(sheet or self.paths.review_sheet, self.paths.root),
            self.cases,
            lambda domain, cases: self.verify(MemoryCases(cases)).execute(domain).failing_cases,
        )

    @cached_property
    def runtime(self) -> RuntimeSettings:
        """Local folders and the credentials path, from the environment."""
        return RuntimeSettings.from_env(os.environ)

    @cached_property
    def taxonomy(self) -> Taxonomy:
        """Every sector tree."""
        return load_taxonomy()

    @cached_property
    def firestore_config(self) -> FirestoreConfig:
        """config/firestore.yaml."""
        return load_firestore_config(self.paths.root / "config" / "firestore.yaml")

    def _confidential(self, domain: str) -> frozenset[str]:
        documents = self.configs.load(domain).documents
        return frozenset(d.doc_id for d in documents if CONFIDENTIAL in d.flags)

    @property
    def working_files(self) -> Path:
        """The only place for a drafting file; it is deleted after the push."""
        return self.runtime.home / "tmp"

    def new_cases(self, domain: str, file: Path) -> list[StoredCase]:
        """The new cases of a drafting file, checked and tagged as private drafts."""
        if not file.resolve().is_relative_to(self.working_files.resolve()):
            raise DraftError(f"drafting files belong in {self.working_files}")
        if not file.is_file():
            raise DraftError(f"no such file: {file}")
        new = read_jsonl(file, NewCase)
        config = self.configs.load(domain)
        issues = check_structure([n.case for n in new], config, self._grader_names)
        errors = [f"{i.case_id}: {i.message}" for i in issues if i.severity is Severity.ERROR]
        if errors:
            raise DraftError("; ".join(errors[:10]))
        licences = {
            doc: f"{CASE_LICENCE}; quotes: {publisher} ({terms})"
            for doc, (publisher, terms) in self._source_terms(domain).items()
        }
        return tag_new(new, self._confidential(domain), licences, self.taxonomy)

    def reference_documents(self, domain: str) -> dict[str, dict[str, dict[str, Any]]]:
        """taxonomy/ and sources/ documents. Confidential sources are left out entirely."""
        terms = self._source_terms(domain)
        hidden = self._confidential(domain)
        return {
            "taxonomy": {k: v.model_dump(mode="json") for k, v in self.taxonomy.sectors.items()},
            "sources": {
                d.doc_id: {
                    "title": d.title,
                    "source_url": d.source_url,
                    "effective_date": d.effective_date.isoformat() if d.effective_date else None,
                    "publisher": terms[d.doc_id][0],
                    "licence": terms[d.doc_id][1],
                    "sector": domain,
                }
                for d in self.configs.load(domain).documents
                if d.doc_id not in hidden and not d.shared_from
            },
        }

    def shared_store(self) -> CachedCases:
        """The shared cases, through the local cache. Backs them up once a week."""
        if self._shared is not None:
            return self._shared
        cache = CaseCache(self.runtime.home / "cache")
        if self.runtime.offline:
            self._shared = CachedCases(cache, None, self.taxonomy)
            return self._shared
        try:
            client, facts = open_firestore(self.runtime.firestore_credentials, self.paths.root)
        except StorageError as exc:
            raise StorageError(f"{exc}. To read the local copy instead, use --offline") from exc
        from trellis_data.storage.firestore_store import FirestoreBudget, FirestoreStore

        config = self.firestore_config

        def check_writable() -> None:
            problems = facts().problems(config)
            if problems:
                raise StorageError("not safe to write: " + "; ".join(problems))

        remote = FirestoreStore(client, FirestoreBudget(client, config), self.taxonomy)
        self._shared = CachedCases(cache, remote, self.taxonomy, check_writable)
        if is_due(self.backups, datetime.now(UTC)):
            self._notify(f"Weekly backup saved: {self.backup()}")
        return self._shared

    @property
    def backups(self) -> Path:
        """Where backups are kept."""
        return self.runtime.home / "backups"

    def backup(self) -> Path:
        """Save every case, old version, source and pack to a new backup file."""
        cases, documents = self.shared_store().everything()
        return write_backup(self.backups, cases, documents, datetime.now(UTC))

    def guidance(self, domain: str) -> str:
        """Drafting guidance (generic prompt + this domain's rules and targets)."""
        return render_guidance(
            load_prompt(self.paths.prompts, PROMPT_VERSION), self.configs.load(domain)
        )
