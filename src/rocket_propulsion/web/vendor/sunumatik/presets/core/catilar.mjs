/* catilar.mjs — ÇATILAR: ayrı sayfaların katalogda tek kart altında toplanması (2026-11-16).
   Üye sayfalar kendi adreslerinde, kendi kabuklarıyla çalışmaya devam eder; katalogda ve ana sayfada yalnız ev sahibi
   kart olur. Sayfa içinde geçiş preset kodu çipindeki çatı düğmesiyle yapılır (core/preset-kodu.mjs): düğme çatıdaki
   sırayı ("2/5") gösterir, açılınca çatının sayfalarını listeler. Yerleşime ve tuvale dokunmaz.

   Üye sayfa <meta name="sunumatik-cati" content="<ev sahibi>"> taşır (build-registry kaydeder, validate-catalog ayrı
   kart istemez). Roket motoru çatıları başlıkta statik bölüm satırı kullanır (roket_motor_ortak/cati.mjs); burada yoktur.

   Neden bu sayfalar: her çatının üyeleri ortak kod paylaşır ya da aynı modeli farklı açıdan gösterir (kanıt: dosyalardaki
   içe aktarmalar, 2026-11-16 denetimi). Çatı ≤ 7 sayfa (Hick). */

export const CATILAR = [
  { ev: 'structural_blocks', ad: { tr: 'Yapısal Analiz', en: 'Structural Analysis' }, uyeler: [
    ['structural_blocks', 'Yapısal Bloklar', 'Structural Blocks'], ['structural_lab', 'Yapısal Laboratuvar', 'Structural Lab'],
    ['structural_3d', '3B Yapısal Bloklar', 'Structural 3D'], ['stress_tensor', 'Gerilme Tensörü', 'Stress Tensor'],
    ['structural_verification', 'Yapısal Doğrulama', 'Structural Verification']] },
  { ev: 'material_blocks', ad: { tr: 'Malzeme', en: 'Materials' }, uyeler: [
    ['material_blocks', 'Malzeme Blokları', 'Material Blocks'], ['material_testing', 'Malzeme Deneyleri', 'Material Testing']] },
  { ev: 'topo_simp_live', ad: { tr: 'Topoloji Optimizasyonu', en: 'Topology Optimisation' }, uyeler: [
    ['topo_simp_live', 'Canlı SIMP', 'Live SIMP'], ['topo_methods', 'Yöntemler', 'Methods'], ['topo_pareto', 'Pareto Cephesi', 'Pareto Front'],
    ['topo_level_set', 'Seviye Kümesi', 'Level Set'], ['topo_heat_branching', 'Isı İletimi', 'Heat Conduction'],
    ['topo_compliant_mechanism', 'Uyumlu Mekanizma', 'Compliant Mechanism'], ['topo_voxel_3d', '3B Voksel', '3D Voxel']] },
  { ev: 'cad_turntable', ad: { tr: 'CAD ve FEA Sonuç Hattı', en: 'CAD and FEA Results Pipeline' }, uyeler: [
    ['cad_turntable', 'Döner Tabla', 'Turntable'], ['load_glyphs', 'Yük İşaretleri', 'Load Glyphs'], ['fea_overlay', 'FEA Örtüsü', 'FEA Overlay'],
    ['topology_morph', 'Topoloji Morfu', 'Topology Morph'], ['tradeoff_lifecycle', 'Takas ve CO₂', 'Trade-off and CO₂']] },
  { ev: 'mechanism_lab', ad: { tr: 'Aksam', en: 'Mechanisms' }, uyeler: [
    ['mechanism_lab', 'Aksam Laboratuvarı', 'Mechanism Lab'], ['physical_rigs', 'Fiziksel Aksam', 'Physical Rigs']] },
  { ev: 'rocket_anatomy', ad: { tr: 'Fırlatma Aracı', en: 'Launch Vehicle' }, uyeler: [
    ['rocket_anatomy', 'Roket Anatomisi', 'Rocket Anatomy'], ['launch_ascent', 'Fırlatma ve Tırmanış', 'Launch and Ascent'],
    ['stage_separation', 'Kademe Ayrılması', 'Stage Separation']] },
  { ev: 'rotorcraft_blocks', ad: { tr: 'Döner Kanat', en: 'Rotorcraft' }, uyeler: [
    ['rotorcraft_blocks', 'Helikopter Blokları', 'Helicopter Blocks'], ['rotorcraft_anatomy', 'Rotor Başlığı', 'Rotor Head'],
    ['rotorcraft_dynamics', 'Uçuş Rejimleri', 'Flight Regimes'], ['rotorcraft_scenes', 'Hikâye', 'Story']] },
  { ev: 'venus_rotorcraft', ad: { tr: 'VESPER Venüs Görevi', en: 'VESPER Venus Mission' }, uyeler: [
    ['venus_rotorcraft', 'Venüs Rotorcraft', 'Venus Rotorcraft'], ['venus_conops', 'Görev Konsepti', 'Concept of Operations'],
    ['venus_architecture', 'Sistem Mimarisi', 'System Architecture']] },
  { ev: 'comms_antenna', ad: { tr: 'Haberleşme Bağlantısı', en: 'Communication Link' }, uyeler: [
    ['comms_antenna', 'Anten ve Yer İstasyonu', 'Antenna and Ground Station'], ['comms_link_budget', 'Bağlantı Bütçesi', 'Link Budget']] },
  { ev: 'gravity_assist', ad: { tr: 'Yerçekimi Yardımı', en: 'Gravity Assist' }, uyeler: [
    ['gravity_assist', 'B-Düzlemi', 'B-Plane'], ['tisserand_graph', 'Tisserand Grafiği', 'Tisserand Graph']] },
  { ev: 'porkchop_explorer', ad: { tr: 'Lambert Transferi', en: 'Lambert Transfer' }, uyeler: [
    ['porkchop_explorer', 'Porkchop Izgarası', 'Porkchop Grid'], ['transfer_explorer', 'Tek Transfer', 'Single Transfer']] },
  { ev: 'cr3bp_lagrange', ad: { tr: 'Üç Cisim (CR3BP)', en: 'Three-Body (CR3BP)' }, uyeler: [
    ['cr3bp_lagrange', 'Lagrange ve Enerji Kapıları', 'Lagrange and Energy Gates'], ['halo_manifolds', 'Halo ve Manifoldlar', 'Halo and Manifolds']] },
  { ev: 'rail_systems', ad: { tr: 'Demiryolu', en: 'Railway' }, uyeler: [
    ['rail_systems', 'Sistemler', 'Systems'], ['railway_blocks_3d', '3B Bloklar', '3D Blocks'], ['railway_worlds_3d', 'Dünyalar', 'Worlds'],
    ['railway_loop_3d', 'Sonsuz Rota', 'Infinite Route']] },
  { ev: 'ml_layer_blocks', ad: { tr: 'Katmanlar ve Mimari', en: 'Layers and Architecture' }, uyeler: [
    ['ml_layer_blocks', 'Katman Blokları', 'Layer Blocks'], ['ml_net_builder', 'Mimari Kurucu', 'Architecture Builder']] },
  { ev: 'ml_loss_functions', ad: { tr: 'Kayıp', en: 'Loss' }, uyeler: [
    ['ml_loss_functions', 'Kayıp Fonksiyonları', 'Loss Functions'], ['ml_loss_landscape', 'Kayıp Yüzeyi', 'Loss Landscape']] },
  { ev: 'street_lights', ad: { tr: 'Gece Işığı', en: 'Night Light' }, uyeler: [
    ['street_lights', 'Sokak Lambaları', 'Street Lamps'], ['firelight', 'Ateş Işığı', 'Fire Light']] },
  { ev: 'chart_scenes', ad: { tr: 'Grafik ve İnfografik', en: 'Charts and Infographics' }, uyeler: [
    ['chart_scenes', 'Grafik Sahneleri', 'Chart Scenes'], ['infographic_blocks', 'İnfografik Blokları', 'Infographic Blocks']] },
  { ev: 'fluid_shore_waves', ad: { tr: 'Sığ Su', en: 'Shallow Water' }, uyeler: [
    ['fluid_shore_waves', 'Kıyıya Gelen Dalga', 'Waves Reaching the Shore'], ['fluid_dam_break', 'Baraj Yıkılması', 'Dam Break']] },
  { ev: 'equation_steps', ad: { tr: 'Denklem', en: 'Equations' }, uyeler: [
    ['equation_steps', 'Türetme', 'Derivation'], ['equation_pen', 'Kalem', 'Pen']] },
  { ev: 'reentry_corridor', ad: { tr: 'Atmosfere Giriş', en: 'Atmospheric Entry' }, uyeler: [
    ['reentry_corridor', 'Giriş Koridoru', 'Re-entry Corridor'], ['entry_dispersion', 'İniş Dağılımı', 'Entry Dispersion']] },
];

/** Sayfanın çatısı (üye ya da ev sahibi), yoksa null. */
export const catiBul = (dizin) => CATILAR.find((c) => c.uyeler.some(([d]) => d === dizin)) ?? null;
