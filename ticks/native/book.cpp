// Fixed-state, allocation-free estimator for validated depth summaries.
// C ABI used by the Python market data reader. Prices in hundredths.
#include <algorithm>
#include <cmath>
#include <type_traits>
#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif
struct Stats {
    double bid, ask, bq, aq, pressure, depth, flow, micro, prob;
    double up, count, right, naive, brier, prior_brier;
    double bias, w_queue, w_depth, w_flow;
};
static_assert(std::is_standard_layout_v<Stats> && sizeof(Stats)==19*sizeof(double));
API int book_abi() noexcept { return 1000+sizeof(Stats); }
API void book_step(Stats* state, double bid, double ask, double bq,
                   double aq, double bs, double az) noexcept {
    auto& s=*state;
    if(s.bid) {
        double move=(bid+ask)-(s.bid+s.ask);
        if (move!=0) {
            int y=move>0;
            double naive=(s.up+1)/(s.count+2);
            s.right+=((s.prob>=.5)==y);
            s.naive+=((naive>=.5)==y);
            s.brier+=(s.prob-y)*(s.prob-y);
            s.prior_brier+=(naive-y)*(naive-y);
            ++s.count;
            s.up+=y;
            double err=.075/std::sqrt(1+s.count/5000)*(y-s.prob);
            s.bias+=err;
            s.w_queue=.99995*s.w_queue+err*s.pressure;
            s.w_depth=.99995*s.w_depth+err*s.depth;
            s.w_flow=.99995*s.w_flow+err*s.flow;
        }
        double flow=(bid>=s.bid?bq:0)-(bid<=s.bid?s.bq:0)
                    +(ask>=s.ask?s.aq:0)-(ask<=s.ask?aq:0);
        s.flow=.80*s.flow+.20*flow/(bq+aq+s.bq+s.aq);
    }
    s.pressure=(bq-aq)/(bq+aq);
    s.depth=(bs-az)/(bs+az);
    s.micro=(ask*bq+bid*aq)/(bq+aq);
    double z=s.bias+s.w_queue*s.pressure+s.w_depth*s.depth+s.w_flow*s.flow;
    s.prob=1/(1+std::exp(-std::clamp(z,-25.,25.)));
    s.bid=bid; s.ask=ask; s.bq=bq; s.aq=aq;
}
