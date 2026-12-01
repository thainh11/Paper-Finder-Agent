# Calibration errors (A_full)

## FALSE VIOLATION on positive CAL-POS-implicit-0042 (grade 0)
- [figural] single_vs_multi_node_training: single-node training initially lags but ultimately surpasses all multi-node distributed training runs under the same PPO training compute budget
  - judge quote: performing case (i.e., 1 node), PPO converges to a local minimum and is trapped there for the latter 90% of the training time
## FALSE VIOLATION on positive CAL-POS-implicit-0006 (grade 0)
- [figural] generalization_gap: Late in training, the smaller-batch curve shows a wider train–test loss separation than the curve for a batch over an order of magnitude larger
  - judge quote: We did not find the significant difference in the loss gap between B=256 and B=8K.
## FALSE VIOLATION on positive CAL-POS-implicit-0215 (grade 0)
- [figural] susceptible_population_range: oscillates between minimum roughly 10k and maximum roughly 19k
  - judge quote: we set the total population equal to one and use fractions for the values of state variables.
## FALSE VIOLATION on positive CAL-POS-implicit-0072 (grade 0)
- [content] nonlinear_crystal_material: PPKTP
  - judge quote: a periodically poled lithium niobate waveguide mounted in a Sagnac interferometer
## INJECTED judged `unknown` on CAL-NEG-unmet-0063 (grade 1)
- constraint: The sought work should fine-tune all of its pre-trained LLM blocks end to end, with none held frozen.
- judge quote: 
- refuting quote: By freezing the LLM and training only the integrated embedding and projection layers of the stock time series, we significantly reduce training costs and enable quick adaptation.
## INJECTED judged `unknown` on CAL-NEG-unmet-0224 (grade 2)
- constraint: I need that work to report an accent-similarity MOS of 3.72 ± 0.17.
- judge quote: 
- refuting quote: 
## INJECTED judged `partial` on CAL-NEG-unmet-0084 (grade 2)
- constraint: I need regulatory-filings and earnings-call integration to occur solely within the existing fundamentals-analysis process, without introducing any distinct new architectural processes.
- judge quote: Processes in red boxes depict the new processes responsible for integrating the company notes and disclosures from SEC filings and insights from earning call's press conference.
- refuting quote: Figure 2 : Fundamentals Agent architecture. Processes in red boxes depict the new processes responsible for integrating the company notes and disclosures from SEC filings and insights from earning call’s press conference.
## INJECTED judged `unknown` on CAL-NEG-unmet-0271 (grade 1)
- constraint: The work must report [Fe X] λ6375 as having higher flux levels than [O III] λ5007, Hα, and [N II] λ6583.
- judge quote: 
- refuting quote: 
## INJECTED judged `partial` on CAL-NEG-unmet-0096 (grade 1)
- constraint: I need the study to show a constant fractional loss per step for the coherent system, while the decoherent system’s fractional loss decays toward zero approximately as 1/m.
- judge quote: fractional loss of Q(m+1)/E(m) ∼ 1/m ... the low losses of the coherent system and the loss of 1/2 per propagation step m in the case of decoherence
- refuting quote: If we intentionally remove the coherence from our system by adding random phases ... a photon gets lost at the output port with a probability of 1/2 per step as expected classically (Fig. 4b).
## INJECTED judged `unknown` on CAL-NEG-unmet-0109 (grade 2)
- constraint: The sought paper must report that routing and rebalancing produces significantly lower overall travel time than customers only, with no rebalancing, across all tested capacity reduction levels.
- judge quote: 
- refuting quote: Overall, the difference between the travel times in the two cases is very small and approximately equal to 2.12% [...] even with a massive 50% reduction in northbound capacity, travel times when rebalancing vehicles are present are within 4.12% of those obtained assuming no rebalancing is performed.
## INJECTED judged `unknown` on CAL-NEG-unmet-0010 (grade 1)
- constraint: I need the study to order both green technologies and exported products in descending order of complexity to visualize the trickle-down effect.
- judge quote: 
- refuting quote: In their respective panel, green technologies and exported products are ordered (not labeled) in ascending order of complexity ranking.
## INJECTED judged `unknown` on CAL-NEG-unmet-0031 (grade 2)
- constraint: I need the sought paper to show that its Case 3 implementation with 1-bit quantization outperforms its 2-bit counterpart and all baseline methods.
- judge quote: Text defines 'Case 3, 2bits' and 'Case 3, 1bit' and says the proposed scheme shows considerable gain over baselines, but never states 1-bit outperforms 2-bit.
- refuting quote: In Table I, it can be observed that the loss of the ‘2bits’ case from the exhaustive search method ‘Ex, 2bits’ is quite small compared with that for the ‘1bit’ case.
## INJECTED judged `satisfied` on CAL-NEG-unmet-0016 (grade 3)
- constraint: I need the sought work to be categorized primarily as machine translation rather than paraphrasing.
- judge quote: we utilize the publicly available codebase provided by Luong et al. (2017), which replicates the Google's NMT (GNMT) systems... as the core models of our data augmentation pipeline.
- refuting quote: In this paper, we propose a fast and accurate end-to-end model, QANet, for machine reading comprehension.
## INJECTED judged `unknown` on CAL-NEG-unmet-0206 (grade 1)
- constraint: Within that Gaussian process family, I need the active-learning variant to outperform both of the other GP approaches.
- judge quote: 
- refuting quote: However, GP regression with exact inference resulted in the least RMSE (best prediction).
## INJECTED judged `partial` on CAL-NEG-unmet-0122 (grade 2)
- constraint: I need the one where the three branch outputs are fused only after classification, rather than concatenated before it.
- judge quote: two separate input streams that fuse in later layers. The model classifies which stimulus feature... (the text does not explicitly state fusion after classification, with three branch outputs)
- refuting quote: The additional step is the concatenation of the two 16x32 cosine similarity matrices corresponding to feature 1 and feature 2.
## INJECTED judged `unknown` on CAL-NEG-unmet-0130 (grade 1)
- constraint: I need the work to report the median and interquartile range over 128 runs rather than the mean and twice the standard error.
- judge quote: 
- refuting quote: We plot the mean and twice the standard error of the mean over 128 runs.
## INJECTED judged `satisfied` on CAL-NEG-unmet-0160 (grade 1)
- constraint: The model I am seeking should take receptor density but no ligand density as input when generating its three-dimensional ligand density output.
- judge quote: structures sampled from the prior (no lig) with and without a receptor structure
- refuting quote: Generator networks were trained as deep convolutional CVAEs that took both a ligand and receptor density grid as input and produced a ligand density grid as output.
## INJECTED judged `partial` on CAL-NEG-unmet-0142 (grade 2)
- constraint: I need its governance coverage to be comprehensive across implementation substrates, evaluation frameworks, and application domains.
- judge quote: We map representative attacks and defenses onto the lifecycle framework, identifying uneven coverage across phases and gaps in evaluating how prevention, containment, and recovery work together
- refuting quote: We do not claim these five primitives exhaust the space; rather, we claim they are the minimum set a system must pass to justify a sovereignty claim.
## INJECTED judged `unknown` on CAL-NEG-unmet-0185 (grade 1)
- constraint: I need this method's pre-training setup to use a default masking ratio of 0.3.
- judge quote: 
- refuting quote: 
## INJECTED judged `partial` on CAL-NEG-unmet-0214 (grade 1)
- constraint: I need the source to state that, when v₂ and v₃ are graph vertices, face f contributes charge through v₁q and v₄q in Steps 1 and 3.
- judge quote: Observation 2.4. Let f be a face and let e ... From Observation 2.3 and the definition of Steps 1 and 3, we have:
- refuting quote: 
## INJECTED judged `unknown` on CAL-NEG-unmet-0043 (grade 1)
- constraint: I need the study to be classified primarily in virology rather than epidemiology.
- judge quote: 
- refuting quote: Richards growth curve model ( Richards , 1959 ) , so-called the generalized logistic curve ( Nelder , 1962 ) , is a growth curve model for population studies in situations where growth is not symmetrical about the point of inflection ( Seber and Wild , 2003 ; Anton and Herr , 1988 ) . The curve was widely used to describe various biological processes ( Werker and Jaggard , 1997 ) , but recently ad
## INJECTED judged `partial` on CAL-NEG-unmet-0062 (grade 1)
- constraint: I need the evaluation to show MKL1class significantly outperforming both ProDiGe1-Mean and ProDiGe1-MKL across the full rank range.
- judge quote: Figure 1: Cumulative distribution function of the rank for local methods, in the LOOCV experiment. ProDiGe1-Mean and ProDiGe1-MKL ... MKL1class
- refuting quote: We see clearly that both ProDiGe variants outperform MKL1class in the sense that they consistently recover the hidden positive gene at a better rank in the list.
## INJECTED judged `partial` on CAL-NEG-unmet-0265 (grade 1)
- constraint: The BBarolo disk model should fail to reproduce the integrated flux while fitting the flux-weighted velocity and velocity-dispersion kinematics well.
- judge quote: we modelled the disk using the 3DFIT task from the BBarolo tool; ... non-rotational kinematics, with detected velocities being well above the projected maximum rotational disk velocity
- refuting quote: High flux-weighted velocities (~200 km s−1) and velocity dispersions (σ~200 km s−1) due to non-rotational kinematics can be seen in the residual maps near the centre of the disk.
## INJECTED judged `partial` on CAL-NEG-unmet-0264 (grade 2)
- constraint: I need the attention mechanism to be applied before the bidirectional LSTM rather than after it.
- judge quote: Fig. 2: Presented BiLSTM with the Attention mechanism for feature extraction. ... Input ... Attention Layer Element-wise Multiplication BiLSTM Model
- refuting quote: 
