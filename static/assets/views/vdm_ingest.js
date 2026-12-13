export const VdmIngestView = {
  name: "VdmIngestView",
  props: { apiFetch: { type: Function, required: true } },
  data() {
    return {
      sourceName: "岸台批测",
      strictCrc: true,
      uploadMsg: "",
      jobs: [],
      recentMsgs: [],
      armorDrafts: [],
      draftCount: 0,
      draftOccurrences: 0,
      previewLine: "",
      previewVerdict: null,
      previewMsg: "",
    };
  },
  async mounted() {
    await this.refresh();
  },
  methods: {
    async refresh() {
      const j = await this.apiFetch("/api/ingest/jobs");
      if (j.ok) this.jobs = j.items;
      const m = await this.apiFetch("/api/messages/recent");
      if (m.ok) this.recentMsgs = m.items;
      const d = await this.apiFetch("/api/armor/drafts");
      if (d.ok) {
        this.armorDrafts = d.items;
        this.draftCount = d.count;
        this.draftOccurrences = d.occurrences;
      }
    },
    async onFile(ev) {
      const file = ev.target.files?.[0];
      if (!file) return;
      const fd = new FormData();
      fd.append("source_name", this.sourceName);
      fd.append("strict_crc", this.strictCrc ? "true" : "false");
      fd.append("file", file);
      const res = await fetch("/api/ingest/upload", { method: "POST", body: fd, credentials: "include" });
      const data = await res.json();
      if (!data.ok) {
        this.uploadMsg = data.message || "上传失败";
      } else {
        const o = data.outcome;
        this.uploadMsg =
          `作业 ${o.job_key} 成功 ${o.ok_count} 失败 ${o.fail_count} ` +
          `草稿廊挂起 ${o.quarantined_count}（廊内累计 ${o.armor_draft_occurrences} 帧次）`;
      }
      await this.refresh();
    },
    async previewOne() {
      const fd = new FormData();
      fd.append("line", this.previewLine);
      fd.append("strict_crc", this.strictCrc ? "true" : "false");
      const res = await fetch("/api/decode/preview", { method: "POST", body: fd, credentials: "include" });
      const data = await res.json();
      this.previewVerdict = data;
      this.previewMsg = data.ok
        ? "解包齐套，可升航迹册"
        : data.fill_gap
          ? `缺口装甲拒译入廊：${data.message}`
          : data.message || "拒译";
    },
  },
  template: `
  <div class="card">
    <h2>VDM 摄入信道</h2>
    <p class="muted">上传 fixtures 中的样例文本或岸台录波，经装甲还原与比特场抽取。缺填充位六比特装甲按锁定口径（乙路径）剥离进装甲草稿廊，不升航迹册。</p>
    <div class="grid2">
      <div>
        <label>来源名称</label>
        <input v-model="sourceName" />
        <label style="margin-top:0.5rem;display:block">
          <input type="checkbox" v-model="strictCrc" /> 严格 NMEA 校验
        </label>
        <div style="margin-top:0.75rem">
          <input type="file" accept=".txt,text/plain" @change="onFile" />
        </div>
        <p v-if="uploadMsg" class="muted">{{ uploadMsg }}</p>
      </div>
      <div>
        <h3 style="margin-top:0">近期作业</h3>
        <table>
          <thead><tr><th>作业</th><th>行</th><th>成</th><th>败</th><th>挂起</th></tr></thead>
          <tbody>
            <tr v-for="j in jobs" :key="j.job_key">
              <td>{{ j.job_key }}</td><td>{{ j.line_count }}</td><td>{{ j.ok_count }}</td>
              <td>{{ j.fail_count }}</td><td>{{ j.quarantined_count }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <h3>单行解包预览</h3>
    <textarea v-model="previewLine" rows="2" style="width:100%"
      placeholder="粘贴一条 AIVDM 电文，含缺填充位的缺口装甲将亮红拒译"></textarea>
    <button class="primary" style="margin-top:0.5rem" @click="previewOne">预览</button>
    <p v-if="previewVerdict" style="margin-top:0.5rem">
      <span class="badge" :class="previewVerdict.green ? 'ok' : 'warn'">
        {{ previewVerdict.green ? '解包齐套绿' : '缺口拒译红' }}
      </span>
      <span class="muted" style="margin-left:0.5rem">{{ previewMsg }}</span>
    </p>

    <h3>装甲草稿廊 <span class="badge" :class="draftOccurrences === 0 ? 'ok' : 'warn'">{{ draftCount }} 型 / {{ draftOccurrences }} 帧次</span></h3>
    <table>
      <thead><tr><th>信道</th><th>装甲串</th><th>声明/应补</th><th>拒因</th><th>次数</th></tr></thead>
      <tbody>
        <tr v-for="row in armorDrafts" :key="row.id">
          <td>{{ row.channel }}</td>
          <td style="font-family:monospace;font-size:0.8rem;max-width:280px;overflow:hidden;text-overflow:ellipsis">{{ row.armored_text }}</td>
          <td>{{ row.declared_fill_bits }} / {{ row.implicit_fill_bits }}</td>
          <td>{{ row.reject_reason }}</td>
          <td>{{ row.occurrence_count }}</td>
        </tr>
        <tr v-if="armorDrafts.length === 0"><td colspan="5" class="muted">草稿廊为空：暂无缺填充位装甲被挂起</td></tr>
      </tbody>
    </table>

    <h3>最新解码册</h3>
    <table>
      <thead><tr><th>序</th><th>信道</th><th>类型</th><th>MMSI</th><th>状态</th></tr></thead>
      <tbody>
        <tr v-for="row in recentMsgs" :key="row.id">
          <td>{{ row.seq_key }}</td><td>{{ row.channel }}</td><td>{{ row.message_type }}</td>
          <td>{{ row.mmsi }}</td><td>{{ row.status }}</td>
        </tr>
      </tbody>
    </table>
  </div>`,
};
