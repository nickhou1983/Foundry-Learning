"""Provision and seed the Foundry IQ Knowledge Base for Contoso Travel Concierge (`travel-concierge-af`).

Creates:
1. Search Index (`contoso-travel-policy-idx`) with 3072-dim `text-embedding-3-large` vector search + Semantic Ranker
2. 5 structured policy articles from `travel-policy.txt` with real embeddings
3. SearchIndexKnowledgeSource (`contoso-travel-policy-ks`) with full citation `source_data_fields`
4. KnowledgeBase (`contoso-travel-policy-kb`) powered by `gpt-5-mini` for Foundry IQ agentic retrieval
"""

from __future__ import annotations

import os
from dotenv import load_dotenv

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from openai import AzureOpenAI
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    AzureOpenAIVectorizer,
    AzureOpenAIVectorizerParameters,
    HnswAlgorithmConfiguration,
    KnowledgeBase,
    KnowledgeBaseAzureOpenAIModel,
    KnowledgeSourceReference,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SearchIndexFieldReference,
    SearchIndexKnowledgeSource,
    SearchIndexKnowledgeSourceParameters,
    SemanticConfiguration,
    SemanticField,
    SemanticPrioritizedFields,
    SemanticSearch,
    VectorSearch,
    VectorSearchProfile,
)
from azure.search.documents.knowledgebases.models import (
    KnowledgeRetrievalLowReasoningEffort as KBRetrievalLowReasoningEffort,
    KnowledgeRetrievalOutputMode as KBRetrievalOutputMode,
)

load_dotenv(override=True)

EMBEDDING_MODEL = os.environ.get("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-large")
EMBEDDING_DIMENSIONS = 3072
CHAT_MODEL = os.environ.get("AZURE_AI_MODEL_DEPLOYMENT_NAME", "gpt-5-mini")

INDEX_NAME = os.environ.get("AZURE_SEARCH_INDEX_NAME", "contoso-travel-policy-idx")
KNOWLEDGE_SOURCE_NAME = os.environ.get("AZURE_SEARCH_KNOWLEDGE_SOURCE_NAME", "contoso-travel-policy-ks")
KNOWLEDGE_BASE_NAME = os.environ.get("AZURE_SEARCH_KNOWLEDGE_BASE_NAME", "contoso-travel-policy-kb")

POLICY_DOCUMENTS = [
    {
        "id": "contoso-policy-2026-art-01",
        "doc_title": "Contoso 员工差旅报销管理规定（2026 版）",
        "clause_number": "第一条",
        "category": "适用范围与总则",
        "page_chunk": (
            "《Contoso 员工差旅报销管理规定（2026 版）》第一条 适用范围："
            "本规定适用于全体正式员工因公出差产生的交通、住宿及餐饮补贴报销"
            "（含中国境内人民币 RMB 报销与海外美元 USD 报销）。"
        ),
    },
    {
        "id": "contoso-policy-2026-art-02",
        "doc_title": "Contoso 员工差旅报销管理规定（2026 版）",
        "clause_number": "第二条",
        "category": "中国境内差旅住宿与餐饮标准（RMB）",
        "page_chunk": (
            "《Contoso 员工差旅报销管理规定（2026 版）》第二条 境内每日餐饮补贴与住宿标准（人民币 RMB）：\n"
            "1. 境内常规出差每日餐饮补贴上限为人民币 120 元/天。\n"
            "2. 因特殊项目需上浮标准的，须在出差前获得部门总监（Director）书面审批，最高不超过人民币 180 元/天。\n"
            "3. 境内一线城市（北京、上海、深圳、广州）住宿标准上限为人民币 800 元/晚，"
            "其他城市（如杭州、成都、苏州、南京等）住宿标准上限为人民币 500 元/晚。"
        ),
    },
    {
        "id": "contoso-policy-2026-art-03",
        "doc_title": "Contoso 员工差旅报销管理规定（2026 版）",
        "clause_number": "第三条",
        "category": "海外及高消费城市出差与机票舱位标准（USD）",
        "page_chunk": (
            "《Contoso 员工差旅报销管理规定（2026 版）》第三条 海外及高消费城市出差标准（美元 USD）：\n"
            "1. 国际标准城市：酒店住宿上限 250 USD/晚，每日餐饮补贴（Per Diem）75 USD/天。\n"
            "2. 国际高消费城市（New York, San Francisco, Tokyo, London, Singapore, Seattle）："
            "酒店住宿上限 350 USD/晚，每日餐饮补贴（Per Diem）100 USD/天。\n"
            "3. 机票舱位规定：飞行时长少于 6 小时必须预订经济舱（Economy）；"
            "6 小时及以上可申请超级经济舱（Premium Economy）；商务舱（Business）须由 VP 级别提前审批。"
        ),
    },
    {
        "id": "contoso-policy-2026-art-04",
        "doc_title": "Contoso 员工差旅报销管理规定（2026 版）",
        "clause_number": "第四条",
        "category": "报销凭证、发票门槛、30日时效与禁止拆分发票红线",
        "page_chunk": (
            "《Contoso 员工差旅报销管理规定（2026 版）》第四条 报销凭证与时效要求：\n"
            "1. 员工须在出差结束后的 30 个自然日内提交完整报销单及合规增值税发票（或海外正式收据）。\n"
            "2. 单笔支出超过人民币 500 元（或 75 USD）必须附带原始明细发票。\n"
            "3. 逾期未提交且无正当理由的，财务部有权拒绝受理。\n"
            "4. 严禁拆分发票规避审批限额，一经发现按违规处理。"
        ),
    },
    {
        "id": "contoso-policy-2026-art-05",
        "doc_title": "Contoso 员工差旅报销管理规定（2026 版）",
        "clause_number": "第五条",
        "category": "三级审批权限矩阵（Approval Matrix）",
        "page_chunk": (
            "《Contoso 员工差旅报销管理规定（2026 版）》第五条 审批权限（Approval Matrix）：\n"
            "1. 报销总额不超过人民币 5,000 元（或 1,000 USD）且未超标的，由直属经理（Direct Manager）审批。\n"
            "2. 报销总额超过人民币 5,000 元（或 1,000 USD）或含超标特批项目的，须由部门总监（Department Director）审批。\n"
            "3. 报销总额超过人民币 20,000 元（或 3,000 USD）的，须由副总裁（VP）审批。"
        ),
    },
]


def provision_foundry_iq() -> None:
    search_endpoint = os.environ.get("AZURE_SEARCH_ENDPOINT")
    openai_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT")
    if not search_endpoint or not openai_endpoint:
        raise RuntimeError("Set AZURE_SEARCH_ENDPOINT and AZURE_OPENAI_ENDPOINT before provisioning Foundry IQ.")

    credential = DefaultAzureCredential()
    index_client = SearchIndexClient(endpoint=search_endpoint, credential=credential)

    print(f"1. Creating/updating Search Index '{INDEX_NAME}' on {search_endpoint} ...")
    fields = [
        SearchField(name="id", type=SearchFieldDataType.String, key=True, filterable=True, sortable=True),
        SearchField(name="doc_title", type=SearchFieldDataType.String, searchable=True, filterable=True, retrievable=True),
        SearchField(name="clause_number", type=SearchFieldDataType.String, searchable=True, filterable=True, retrievable=True),
        SearchField(name="category", type=SearchFieldDataType.String, searchable=True, filterable=True, retrievable=True),
        SearchField(name="page_chunk", type=SearchFieldDataType.String, searchable=True, retrievable=True),
        SearchField(
            name="chunk_vector",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            retrievable=False,
            stored=False,
            vector_search_dimensions=EMBEDDING_DIMENSIONS,
            vector_search_profile_name="hnsw_profile",
        ),
    ]

    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw_alg")],
        vectorizers=[
            AzureOpenAIVectorizer(
                vectorizer_name="aoai_vectorizer",
                parameters=AzureOpenAIVectorizerParameters(
                    resource_url=openai_endpoint,
                    deployment_name=EMBEDDING_MODEL,
                    model_name=EMBEDDING_MODEL,
                ),
            )
        ],
        profiles=[
            VectorSearchProfile(
                name="hnsw_profile",
                algorithm_configuration_name="hnsw_alg",
                vectorizer_name="aoai_vectorizer",
            )
        ],
    )

    semantic_search = SemanticSearch(
        default_configuration_name="semantic_config",
        configurations=[
            SemanticConfiguration(
                name="semantic_config",
                prioritized_fields=SemanticPrioritizedFields(
                    title_field=SemanticField(field_name="doc_title"),
                    content_fields=[SemanticField(field_name="page_chunk")],
                    keywords_fields=[
                        SemanticField(field_name="clause_number"),
                        SemanticField(field_name="category"),
                    ],
                ),
            )
        ],
    )

    index = SearchIndex(
        name=INDEX_NAME,
        description="Contoso 员工差旅报销管理规定（2026 版）混合检索索引（Foundry IQ）",
        fields=fields,
        vector_search=vector_search,
        semantic_search=semantic_search,
    )
    index_client.create_or_update_index(index)
    print(f"   [OK] Index '{INDEX_NAME}' ready.")

    print(f"2. Generating embeddings via '{EMBEDDING_MODEL}' and uploading {len(POLICY_DOCUMENTS)} policy clauses ...")
    token_provider = get_bearer_token_provider(credential, "https://cognitiveservices.azure.com/.default")
    aoai_client = AzureOpenAI(
        azure_endpoint=openai_endpoint,
        api_version="2024-10-21",
        azure_ad_token_provider=token_provider,
    )
    docs_to_upload = []
    for doc in POLICY_DOCUMENTS:
        emb = aoai_client.embeddings.create(input=doc["page_chunk"], model=EMBEDDING_MODEL)
        payload = dict(doc)
        payload["chunk_vector"] = emb.data[0].embedding
        docs_to_upload.append(payload)

    search_client = SearchClient(endpoint=search_endpoint, index_name=INDEX_NAME, credential=credential)
    upload_results = search_client.upload_documents(documents=docs_to_upload)
    succeeded = sum(1 for r in upload_results if r.succeeded)
    print(f"   [OK] Uploaded {succeeded}/{len(docs_to_upload)} documents to '{INDEX_NAME}'.")

    print(f"3. Creating/updating Foundry IQ KnowledgeSource '{KNOWLEDGE_SOURCE_NAME}' ...")
    knowledge_source = SearchIndexKnowledgeSource(
        name=KNOWLEDGE_SOURCE_NAME,
        description="Contoso 员工差旅报销管理规定（2026 版）条款知识源，涵盖境内人民币标准、海外美元标准、机票舱位、30天报销时效与三级审批矩阵。",
        search_index_parameters=SearchIndexKnowledgeSourceParameters(
            search_index_name=INDEX_NAME,
            source_data_fields=[
                SearchIndexFieldReference(name="id"),
                SearchIndexFieldReference(name="doc_title"),
                SearchIndexFieldReference(name="clause_number"),
                SearchIndexFieldReference(name="category"),
                SearchIndexFieldReference(name="page_chunk"),
            ],
        ),
    )
    index_client.create_or_update_knowledge_source(knowledge_source)
    print(f"   [OK] KnowledgeSource '{KNOWLEDGE_SOURCE_NAME}' ready.")

    print(f"4. Creating/updating Foundry IQ KnowledgeBase '{KNOWLEDGE_BASE_NAME}' ...")
    aoai_kb_params = AzureOpenAIVectorizerParameters(
        resource_url=openai_endpoint,
        deployment_name=CHAT_MODEL,
        model_name=CHAT_MODEL,
    )
    knowledge_base = KnowledgeBase(
        name=KNOWLEDGE_BASE_NAME,
        description="Contoso 员工差旅报销管理规定（2026 版）Foundry IQ 智能体知识库",
        retrieval_instructions=(
            "针对员工差旅额度测算（境内 RMB / 海外 USD）、机票舱位要求、发票门槛、30日提交时效及三级审批矩阵，"
            "拆解子查询并精准召回《Contoso 员工差旅报销管理规定（2026 版）》第一条至第五条对应条款。"
        ),
        answer_instructions=(
            "请严格依据检索到的《Contoso 员工差旅报销管理规定（2026 版）》条款原文提供准确的条款编号、金额上限、币种、时效与审批级别，保留引用标记。"
        ),
        output_mode=KBRetrievalOutputMode.EXTRACTIVE_DATA,
        retrieval_reasoning_effort=KBRetrievalLowReasoningEffort(),
        knowledge_sources=[KnowledgeSourceReference(name=KNOWLEDGE_SOURCE_NAME)],
        models=[KnowledgeBaseAzureOpenAIModel(azure_open_ai_parameters=aoai_kb_params)],
    )
    index_client.create_or_update_knowledge_base(knowledge_base)
    print(f"   [OK] KnowledgeBase '{KNOWLEDGE_BASE_NAME}' ready.")


if __name__ == "__main__":
    provision_foundry_iq()
